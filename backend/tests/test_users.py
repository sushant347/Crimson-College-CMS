"""
User & student-profile administration: department scoping.

Mirrors the pattern already covered for complaints.py and notices.py — a
Faculty account is confined to its own department, and a staff account with
no department set fails closed rather than seeing the whole campus.
"""

import pytest


class TestListUsersScoping:
    def test_admin_sees_everyone(self, client, users):
        body = client.get("/api/users", headers=users["admin"]).json()
        emails = {u["email"] for u in body}
        assert "teacher2@test.np" in emails
        assert "student3@test.np" in emails

    @pytest.mark.security
    def test_faculty_is_confined_to_their_own_department(self, client, users):
        """faculty@test.np and teacher@test.np are BCA; teacher2/student3 are BCIS."""
        emails = {u["email"] for u in client.get("/api/users", headers=users["faculty"]).json()}
        assert "teacher@test.np" in emails
        assert "student1@test.np" in emails
        assert "teacher2@test.np" not in emails
        assert "student3@test.np" not in emails

    @pytest.mark.security
    def test_teacher_and_student_cannot_list_users(self, client, users):
        assert client.get("/api/users", headers=users["teacher"]).status_code == 403


class TestDepartmentFilterCombinesWithRole:
    """
    An Admin's Department filter and Role filter must AND together: BCA +
    Student shows BCA's students, BCA + Teacher shows BCA's teachers, and so
    on — never falling back to "every role" or "every department".
    """

    def test_department_alone_returns_both_staff_and_students(self, client, users):
        emails = {u["email"] for u in
                  client.get("/api/users?department=BCA", headers=users["admin"]).json()}
        assert "teacher@test.np" in emails       # BCA staff
        assert "student1@test.np" in emails      # BCA student
        assert "teacher2@test.np" not in emails  # BCIS staff
        assert "student3@test.np" not in emails  # BCIS student

    def test_department_plus_student_role(self, client, users):
        body = client.get("/api/users?department=BCA&role=Student", headers=users["admin"]).json()
        emails = {u["email"] for u in body}
        assert emails == {"student1@test.np", "student2@test.np", "student4@test.np"}

    def test_department_plus_teacher_role(self, client, users):
        body = client.get("/api/users?department=BCA&role=Teacher", headers=users["admin"]).json()
        assert {u["email"] for u in body} == {"teacher@test.np"}

    def test_switching_department_switches_the_result(self, client, users):
        bcis = {u["email"] for u in
                client.get("/api/users?department=BCIS&role=Student", headers=users["admin"]).json()}
        assert bcis == {"student3@test.np"}

    @pytest.mark.security
    def test_faculty_cannot_widen_past_their_own_department_with_the_filter(self, client, users):
        """A Faculty caller passing a foreign department is still confined to their own."""
        emails = {u["email"] for u in
                  client.get("/api/users?department=BCIS", headers=users["faculty"]).json()}
        assert "teacher2@test.np" not in emails
        assert "student3@test.np" not in emails


class TestUserRoleCounts:
    def test_admin_gets_true_totals_unaffected_by_role_filter(self, client, users):
        """
        This is the bug report: switching the list to role=Student must not
        make the Teacher/Faculty/Admin summary cards read 0 — they were
        being computed from the already role-filtered page of rows.
        """
        counts = client.get("/api/users/role-counts", headers=users["admin"]).json()
        assert counts == {"Student": 4, "Teacher": 2, "Faculty": 2, "Admin": 1}

    @pytest.mark.security
    def test_faculty_counts_are_confined_to_their_own_department(self, client, users):
        """faculty/teacher are BCA; faculty2/teacher2 are BCIS."""
        counts = client.get("/api/users/role-counts", headers=users["faculty"]).json()
        assert counts["Teacher"] == 1
        assert counts["Faculty"] == 1
        assert counts["Student"] == 3   # student1, student2, student_other_sem

    @pytest.mark.security
    def test_teacher_and_student_cannot_read_role_counts(self, client, users):
        assert client.get("/api/users/role-counts", headers=users["teacher"]).status_code == 403
        assert client.get("/api/users/role-counts", headers=users["student"]).status_code == 403
        assert client.get("/api/users", headers=users["student"]).status_code == 403


class TestGetUserScoping:
    @pytest.mark.security
    def test_faculty_can_read_their_own_department(self, client, users):
        response = client.get(f"/api/users/{users['ids']['teacher']}", headers=users["faculty"])
        assert response.status_code == 200

    @pytest.mark.security
    def test_faculty_cannot_read_another_departments_staff(self, client, users):
        response = client.get(f"/api/users/{users['ids']['teacher_other']}",
                              headers=users["faculty"])
        assert response.status_code == 403

    @pytest.mark.security
    def test_faculty_cannot_read_a_student_outside_their_department(self, client, users):
        response = client.get(f"/api/users/{users['ids']['student_other_dept']}",
                              headers=users["faculty"])
        assert response.status_code == 403

    def test_faculty_can_read_a_student_in_their_department(self, client, users):
        response = client.get(f"/api/users/{users['ids']['student']}", headers=users["faculty"])
        assert response.status_code == 200

    def test_admin_can_read_anyone(self, client, users):
        response = client.get(f"/api/users/{users['ids']['teacher_other']}",
                              headers=users["admin"])
        assert response.status_code == 200

    @pytest.mark.security
    def test_teacher_and_student_cannot_use_this_route(self, client, users):
        assert client.get(f"/api/users/{users['ids']['admin']}",
                          headers=users["teacher"]).status_code == 403
        assert client.get(f"/api/users/{users['ids']['admin']}",
                          headers=users["student"]).status_code == 403


class TestListStudentsScoping:
    @pytest.mark.security
    def test_a_student_cannot_list_classmates(self, client, users):
        """Roll numbers and phone numbers are not a plain Student's to browse."""
        assert client.get("/api/users/students", headers=users["student"]).status_code == 403

    @pytest.mark.security
    def test_teacher_sees_only_their_own_department(self, client, users):
        rolls = {s["roll_no"] for s in
                 client.get("/api/users/students", headers=users["teacher"]).json()}
        assert "24080001" in rolls        # student1 — BCA
        assert "24080003" not in rolls    # student3 — BCIS

    def test_admin_sees_every_department(self, client, users):
        rolls = {s["roll_no"] for s in
                 client.get("/api/users/students", headers=users["admin"]).json()}
        assert "24080003" in rolls


class TestUserManagement:
    @pytest.mark.security
    def test_only_admin_can_create_a_user(self, client, users):
        response = client.post("/api/users", headers=users["faculty"], json={
            "email": "new-staff@test.np", "password": "Campus@123", "role": "Teacher"})
        assert response.status_code == 403

    def test_admin_can_create_a_staff_account(self, client, users):
        response = client.post("/api/users", headers=users["admin"], json={
            "email": "new-staff@test.np", "password": "Campus@123",
            "role": "Teacher", "department": "BCA"})
        assert response.status_code == 201
        assert response.json()["role"] == "Teacher"

    @pytest.mark.security
    def test_only_admin_can_delete_a_user(self, client, users):
        response = client.delete(f"/api/users/{users['ids']['teacher']}",
                                 headers=users["faculty"])
        assert response.status_code == 403
