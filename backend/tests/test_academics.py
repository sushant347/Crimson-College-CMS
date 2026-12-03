"""Academic module: subjects, timetable clashes, attendance, results, assignments."""

import datetime as dt

import pytest


class TestSubjectScoping:
    def test_student_sees_only_enrolled_subjects(self, client, users, subject):
        subject(code="CMP202", semester=3, department="BCA")
        subject(code="CMP204", semester=3, department="BCIS", teacher_id=5)
        codes = [s["code"] for s in
                 client.get("/api/academics/subjects", headers=users["student"]).json()]
        assert codes == ["CMP202"]

    def test_teacher_sees_only_assigned_subjects(self, client, users, subject):
        subject(code="CMP202", teacher_id=4)
        subject(code="CMP204", department="BCIS", teacher_id=5)
        codes = [s["code"] for s in
                 client.get("/api/academics/subjects", headers=users["teacher"]).json()]
        assert codes == ["CMP202"]

    def test_admin_sees_everything(self, client, users, subject):
        subject(code="CMP202")
        subject(code="CMP204", department="BCIS", teacher_id=5)
        assert len(client.get("/api/academics/subjects", headers=users["admin"]).json()) == 2

    @pytest.mark.security
    def test_teacher_cannot_create_a_subject(self, client, users):
        response = client.post("/api/academics/subjects", headers=users["teacher"],
                               json={"name": "X", "code": "X1", "semester": 3})
        assert response.status_code == 403

    def test_duplicate_code_rejected(self, client, users, subject):
        subject(code="CMP202")
        response = client.post("/api/academics/subjects", headers=users["faculty"],
                               json={"name": "Other", "code": "CMP202", "semester": 3})
        assert response.status_code == 400

    def test_a_student_cannot_be_assigned_as_teacher(self, client, users):
        response = client.post("/api/academics/subjects", headers=users["faculty"],
                               json={"name": "X", "code": "X9", "semester": 3, "teacher_id": 6})
        assert response.status_code == 400

    @pytest.mark.security
    def test_faculty_cannot_create_a_subject_for_another_department(self, client, users):
        response = client.post("/api/academics/subjects", headers=users["faculty"], json={
            "name": "X", "code": "X2", "semester": 3, "department": "BCIS"})
        assert response.status_code == 403

    def test_faculty_omitting_department_defaults_to_their_own(self, client, users):
        response = client.post("/api/academics/subjects", headers=users["faculty"], json={
            "name": "X", "code": "X3", "semester": 3})
        assert response.status_code == 201
        assert response.json()["department"] == "BCA"

    @pytest.mark.security
    def test_faculty_cannot_move_a_subject_to_another_department(self, client, users, subject):
        s = subject(code="CMP210", department="BCA")
        response = client.put(f"/api/academics/subjects/{s['subject_id']}",
                              headers=users["faculty"], json={"department": "BCIS"})
        assert response.status_code == 403

    def test_faculty_can_edit_a_subject_in_their_own_department(self, client, users, subject):
        s = subject(code="CMP211", department="BCA")
        response = client.put(f"/api/academics/subjects/{s['subject_id']}",
                              headers=users["faculty"], json={"credit_hours": 4})
        assert response.status_code == 200
        assert response.json()["credit_hours"] == 4


class TestCreditHours:
    """
    A full-year nursing practical is worth far more than a lecture course.

    The published B.Sc.Nursing curriculum puts "Medical Surgical & Geriatric
    Nursing (P)" at 22 credits, and the seeder loads that verbatim. An earlier
    ceiling of 10 accepted those rows into the database but rejected them on the
    way back *out*, so every subject and result listing became a 500 — the
    response model, not the request, was doing the rejecting. These tests pin
    both directions.
    """

    def test_a_practical_worth_22_credits_is_accepted(self, client, users):
        response = client.post(
            "/api/academics/subjects", headers=users["faculty"],
            json={"name": "Medical Surgical & Geriatric Nursing (P)",
                  "code": "BSN252", "semester": 4, "department": "BCA",
                  "credit_hours": 22},
        )
        assert response.status_code == 201, response.text
        assert response.json()["credit_hours"] == 22

    def test_such_a_subject_can_still_be_listed(self, client, users):
        client.post("/api/academics/subjects", headers=users["faculty"],
                    json={"name": "Midwifery I, II & III (P)", "code": "BSN351",
                          "semester": 4, "department": "BCA", "credit_hours": 20})
        response = client.get("/api/academics/subjects", headers=users["admin"])
        assert response.status_code == 200, response.text
        assert [s["credit_hours"] for s in response.json()] == [20]

    def test_an_absurd_credit_value_is_still_refused(self, client, users):
        response = client.post(
            "/api/academics/subjects", headers=users["faculty"],
            json={"name": "X", "code": "X8", "semester": 3, "credit_hours": 500},
        )
        assert response.status_code == 422


class TestScheduleClashDetection:
    """A timetable is only valid if room, teacher and cohort all hold."""

    def _slot(self, client, users, subject_id, room="203",
              day="Monday", time_slot="10:15 - 11:15"):
        return client.post("/api/academics/schedule", headers=users["faculty"], json={
            "subject_id": subject_id, "day_of_week": day,
            "time_slot": time_slot, "room": room})

    def test_creates_a_valid_slot(self, client, users, subject):
        assert self._slot(client, users, subject()["subject_id"]).status_code == 201

    def test_room_clash_rejected(self, client, users, subject):
        a = subject(code="CMP202", department="BCA")
        b = subject(code="CMP204", department="BCIS", teacher_id=5)
        self._slot(client, users, a["subject_id"], room="203")
        response = self._slot(client, users, b["subject_id"], room="203")
        assert response.status_code == 400
        assert "Room" in response.json()["detail"]

    def test_teacher_clash_rejected(self, client, users, subject):
        a = subject(code="CMP202", teacher_id=4)
        b = subject(code="CMP205", teacher_id=4)
        self._slot(client, users, a["subject_id"], room="203")
        response = self._slot(client, users, b["subject_id"], room="999")
        assert response.status_code == 400
        assert "already teaching" in response.json()["detail"]

    def test_cohort_clash_rejected(self, client, users, subject):
        """Same semester and department cannot be double-booked."""
        a = subject(code="CMP202", semester=3, department="BCA", teacher_id=4)
        b = subject(code="CMP205", semester=3, department="BCA", teacher_id=5)
        self._slot(client, users, a["subject_id"], room="203")
        response = self._slot(client, users, b["subject_id"], room="999")
        assert response.status_code == 400
        assert "Semester 3" in response.json()["detail"]

    def test_dry_run_reports_a_free_slot(self, client, users, subject):
        response = client.post("/api/academics/schedule/check-clash",
                               headers=users["faculty"], json={
                                   "subject_id": subject()["subject_id"],
                                   "day_of_week": "Tuesday",
                                   "time_slot": "08:00 - 09:00", "room": "404"})
        assert response.status_code == 200


class TestAttendance:
    def _mark(self, client, users, subject_id, date, records, who="teacher"):
        return client.post("/api/academics/attendance", headers=users[who], json={
            "subject_id": subject_id, "date": date, "records": records})

    def test_bulk_mark(self, client, users, subject, past_date):
        s = subject()
        response = self._mark(client, users, s["subject_id"], past_date(),
                              [{"student_id": 1, "status": "Present"},
                               {"student_id": 2, "status": "Absent"}])
        assert response.status_code == 201

    def test_resubmitting_updates_rather_than_failing(self, client, users, subject, past_date):
        """The unique constraint must not turn a correction into an error."""
        s = subject()
        day = past_date()
        self._mark(client, users, s["subject_id"], day, [{"student_id": 1, "status": "Present"}])
        response = self._mark(client, users, s["subject_id"], day,
                              [{"student_id": 1, "status": "Absent"}])
        assert response.status_code == 201
        assert "updated" in response.json()["detail"]

    @pytest.mark.security
    def test_teacher_cannot_mark_another_teachers_subject(self, client, users, subject, past_date):
        s = subject(teacher_id=4)
        response = self._mark(client, users, s["subject_id"], past_date(),
                              [{"student_id": 1, "status": "Present"}], who="teacher_other")
        assert response.status_code == 403

    def test_future_date_rejected(self, client, users, subject):
        s = subject()
        future = (dt.date.today() + dt.timedelta(days=2)).isoformat()
        response = self._mark(client, users, s["subject_id"], future,
                              [{"student_id": 1, "status": "Present"}])
        assert response.status_code == 400

    def test_duplicate_student_in_payload_rejected(self, client, users, subject, past_date):
        s = subject()
        response = self._mark(client, users, s["subject_id"], past_date(),
                              [{"student_id": 1, "status": "Present"},
                               {"student_id": 1, "status": "Absent"}])
        assert response.status_code == 400

    def test_unknown_student_rejected(self, client, users, subject, past_date):
        s = subject()
        response = self._mark(client, users, s["subject_id"], past_date(),
                              [{"student_id": 9999, "status": "Present"}])
        assert response.status_code == 400

    @pytest.mark.security
    def test_student_cannot_mark_attendance(self, client, users, subject, past_date):
        s = subject()
        response = self._mark(client, users, s["subject_id"], past_date(),
                              [{"student_id": 1, "status": "Present"}], who="student")
        assert response.status_code == 403


class TestAttendanceListScoping:
    """The raw attendance list must not let staff pull any student by id."""

    @pytest.mark.security
    def test_staff_is_confined_to_their_own_department(self, client, users, subject, past_date):
        s = subject()  # BCA
        client.post("/api/academics/attendance", headers=users["teacher"], json={
            "subject_id": s["subject_id"], "date": past_date(),
            "records": [{"student_id": 1, "status": "Present"},
                        {"student_id": 3, "status": "Present"}]})
        seen = {row["student_id"] for row in
                client.get("/api/academics/attendance", headers=users["teacher"]).json()}
        assert 1 in seen
        assert 3 not in seen

    @pytest.mark.security
    def test_a_student_id_filter_cannot_widen_the_view(self, client, users, subject, past_date):
        s = subject()
        client.post("/api/academics/attendance", headers=users["teacher"], json={
            "subject_id": s["subject_id"], "date": past_date(),
            "records": [{"student_id": 3, "status": "Present"}]})
        response = client.get("/api/academics/attendance?student_id=3", headers=users["teacher"])
        assert response.json() == []

    def test_admin_sees_every_department(self, client, users, subject, past_date):
        s = subject()
        client.post("/api/academics/attendance", headers=users["teacher"], json={
            "subject_id": s["subject_id"], "date": past_date(),
            "records": [{"student_id": 1, "status": "Present"},
                        {"student_id": 3, "status": "Present"}]})
        seen = {row["student_id"] for row in
                client.get("/api/academics/attendance", headers=users["admin"]).json()}
        assert {1, 3} <= seen


class TestResultsListScoping:
    """Same rule for the raw marks list."""

    @pytest.mark.security
    def test_staff_is_confined_to_their_own_department(self, client, users, subject):
        s = subject()  # BCA
        for student_id in (1, 3):
            client.post("/api/academics/results", headers=users["teacher"], json={
                "student_id": student_id, "subject_id": s["subject_id"],
                "exam_type": "Internal 1", "marks": 10, "max_marks": 20})
        seen = {row["student_id"] for row in
                client.get("/api/academics/results", headers=users["teacher"]).json()}
        assert 1 in seen
        assert 3 not in seen

    @pytest.mark.security
    def test_a_student_id_filter_cannot_widen_the_view(self, client, users, subject):
        s = subject()
        client.post("/api/academics/results", headers=users["teacher"], json={
            "student_id": 3, "subject_id": s["subject_id"],
            "exam_type": "Internal 1", "marks": 10, "max_marks": 20})
        response = client.get("/api/academics/results?student_id=3", headers=users["teacher"])
        assert response.json() == []


class TestAttendanceTimeseries:
    @pytest.fixture
    def marked(self, client, users, subject, past_date):
        s = subject()
        for offset, status in ((3, "Present"), (2, "Absent"), (1, "Present")):
            client.post("/api/academics/attendance", headers=users["teacher"], json={
                "subject_id": s["subject_id"], "date": past_date(offset),
                "records": [{"student_id": 1, "status": status}]})
        return s

    def test_returns_all_four_chart_series(self, client, users, marked):
        body = client.get("/api/academics/attendance/student/1",
                          headers=users["student"]).json()
        assert len(body["by_date"]) == 3
        assert len(body["by_month"]) >= 1
        assert len(body["by_subject"]) == 1
        assert [p["label"] for p in body["status_split"]] == ["Present", "Absent"]

    def test_totals_reconcile(self, client, users, marked):
        body = client.get("/api/academics/attendance/student/1",
                          headers=users["student"]).json()
        assert body["total_present"] + body["total_absent"] == body["total_classes"]
        assert body["overall_percentage"] == 66.67

    def test_nested_series_align_with_the_shared_axis(self, client, users, marked):
        body = client.get("/api/academics/attendance/student/1",
                          headers=users["student"]).json()
        assert len(body["by_subject"][0]["points"]) == len(body["by_date"])

    @pytest.mark.security
    def test_student_cannot_read_another_students_timeseries(self, client, users, marked):
        response = client.get("/api/academics/attendance/student/2", headers=users["student"])
        assert response.status_code == 403

    def test_staff_can_read_a_same_department_students_timeseries(self, client, users, marked):
        """student2 is BCA, same as the fixture teacher."""
        assert client.get("/api/academics/attendance/student/2",
                          headers=users["teacher"]).status_code == 200

    @pytest.mark.security
    def test_staff_cannot_read_another_departments_student_timeseries(self, client, users, marked):
        """student_other_dept (id 3) is BCIS — outside the fixture teacher's BCA."""
        response = client.get("/api/academics/attendance/student/3", headers=users["teacher"])
        assert response.status_code == 403


class TestResultPublishing:
    """Entering marks and releasing them are deliberately different privileges."""

    @pytest.fixture
    def entered(self, client, users, subject):
        s = subject()
        response = client.post("/api/academics/results", headers=users["teacher"], json={
            "student_id": 1, "subject_id": s["subject_id"],
            "exam_type": "Internal 1", "marks": 18, "max_marks": 20})
        assert response.status_code == 201
        return response.json()

    def test_marks_are_created_unpublished(self, entered):
        assert entered["is_published"] is False
        assert entered["percentage"] == 90.0

    def test_the_listing_is_bounded(self, client, users, subject):
        """
        Results is the largest table the API serves. Unbounded, a staff listing
        returned every row — about thirty seconds against the seeded database,
        which reads as a hang. The window is capped, and asking for more than
        the cap is refused rather than quietly honoured.
        """
        s = subject()
        for i, exam in enumerate(("Internal 1", "Internal 2", "Semester")):
            client.post("/api/academics/results", headers=users["teacher"], json={
                "student_id": 1, "subject_id": s["subject_id"],
                "exam_type": exam, "marks": 10 + i, "max_marks": 20})

        assert len(client.get("/api/academics/results?limit=2",
                              headers=users["admin"]).json()) == 2
        assert len(client.get("/api/academics/results?skip=2",
                              headers=users["admin"]).json()) == 1
        assert client.get("/api/academics/results?limit=99999",
                          headers=users["admin"]).status_code == 422

    def test_student_cannot_see_unpublished_marks(self, client, users, entered):
        assert client.get("/api/academics/results", headers=users["student"]).json() == []

    @pytest.mark.security
    def test_teacher_cannot_publish(self, client, users, entered):
        response = client.put(f"/api/academics/results/{entered['result_id']}/publish",
                              headers=users["teacher"], json={"is_published": True})
        assert response.status_code == 403

    def test_faculty_can_publish(self, client, users, entered):
        response = client.put(f"/api/academics/results/{entered['result_id']}/publish",
                              headers=users["faculty"], json={"is_published": True})
        assert response.status_code == 200
        assert response.json()["published_at"] is not None
        assert len(client.get("/api/academics/results", headers=users["student"]).json()) == 1

    def test_editing_marks_revokes_publication(self, client, users, entered, subject):
        """A student must never read a figure that has since been corrected."""
        client.put(f"/api/academics/results/{entered['result_id']}/publish",
                   headers=users["faculty"], json={"is_published": True})
        response = client.put(f"/api/academics/results/{entered['result_id']}",
                              headers=users["teacher"], json={"marks": 15})
        assert response.json()["is_published"] is False
        assert client.get("/api/academics/results", headers=users["student"]).json() == []

    def test_marks_above_maximum_rejected(self, client, users, subject):
        s = subject()
        response = client.post("/api/academics/results", headers=users["teacher"], json={
            "student_id": 1, "subject_id": s["subject_id"],
            "exam_type": "Semester", "marks": 90, "max_marks": 80})
        assert response.status_code == 400

    def test_batch_publish(self, client, users, subject):
        s = subject()
        for student_id in (1, 2):
            client.post("/api/academics/results", headers=users["teacher"], json={
                "student_id": student_id, "subject_id": s["subject_id"],
                "exam_type": "Semester", "marks": 60, "max_marks": 80})
        response = client.put("/api/academics/results/publish-batch",
                              headers=users["faculty"],
                              json={"subject_id": s["subject_id"],
                                    "exam_type": "Semester", "is_published": True})
        assert response.status_code == 200
        assert "2 result" in response.json()["detail"]


class TestSemesterPerformance:
    def test_aggregates_with_a_letter_grade(self, client, users, subject):
        s = subject()
        result = client.post("/api/academics/results", headers=users["teacher"], json={
            "student_id": 1, "subject_id": s["subject_id"],
            "exam_type": "Semester", "marks": 68, "max_marks": 80}).json()
        client.put(f"/api/academics/results/{result['result_id']}/publish",
                   headers=users["faculty"], json={"is_published": True})

        body = client.get("/api/academics/results/student/1", headers=users["student"]).json()
        assert body["subjects_graded"] == 1
        assert body["overall_percentage"] == 85.0
        assert body["overall_grade"] in {"A", "A-", "B+"}

    def test_staff_see_the_pending_publication_count(self, client, users, subject):
        s = subject()
        client.post("/api/academics/results", headers=users["teacher"], json={
            "student_id": 1, "subject_id": s["subject_id"],
            "exam_type": "Semester", "marks": 60, "max_marks": 80})
        assert client.get("/api/academics/results/student/1",
                          headers=users["faculty"]).json()["pending_publication"] == 1
        assert client.get("/api/academics/results/student/1",
                          headers=users["student"]).json()["pending_publication"] == 0

    @pytest.mark.security
    def test_staff_cannot_read_another_departments_semester_performance(self, client, users, subject):
        s = subject()  # BCA
        client.post("/api/academics/results", headers=users["faculty_other"], json={
            "student_id": 3, "subject_id": s["subject_id"],
            "exam_type": "Semester", "marks": 50, "max_marks": 80})
        response = client.get("/api/academics/results/student/3", headers=users["teacher"])
        assert response.status_code == 403


class TestAssignments:
    def test_teacher_posts_for_their_own_subject(self, client, users, subject):
        s = subject()
        response = client.post("/api/academics/assignments", headers=users["teacher"], json={
            "subject_id": s["subject_id"], "title": "Lab 1",
            "due_date": (dt.date.today() + dt.timedelta(days=7)).isoformat()})
        assert response.status_code == 201

    @pytest.mark.security
    def test_teacher_cannot_post_for_another_subject(self, client, users, subject):
        s = subject(teacher_id=4)
        response = client.post("/api/academics/assignments", headers=users["teacher_other"],
                               json={"subject_id": s["subject_id"], "title": "No",
                                     "due_date": dt.date.today().isoformat()})
        assert response.status_code == 403

    def test_students_see_only_their_own_semester(self, client, users, subject):
        s = subject(semester=3, department="BCA")
        client.post("/api/academics/assignments", headers=users["teacher"], json={
            "subject_id": s["subject_id"], "title": "Lab 1",
            "due_date": dt.date.today().isoformat()})
        assert len(client.get("/api/academics/assignments",
                              headers=users["student"]).json()) == 1
        assert client.get("/api/academics/assignments",
                          headers=users["student_other_dept"]).json() == []
