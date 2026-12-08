"""Notices, Lost & Found, analytics, audit trail, and configuration guards."""

import datetime as dt

import pytest


# ═════════════════════════════════════════════════════════════════════════════
class TestNoticeTargeting:
    @pytest.fixture(autouse=True)
    def board(self, client, users):
        admin = users["admin"]
        for title, role, dept in [
            ("Global", None, None),
            ("Students only", "Student", None),
            ("BCA only", None, "BCA"),
            ("BCA students", "Student", "BCA"),
            ("Teachers only", "Teacher", None),
        ]:
            client.post("/api/notices", headers=admin, json={
                "title": title, "body": "x", "target_role": role, "target_dept": dept})

    def _titles(self, client, header):
        return sorted(n["title"] for n in client.get("/api/notices", headers=header).json())

    def test_bca_student_sees_the_right_four(self, client, users):
        assert self._titles(client, users["student"]) == [
            "BCA only", "BCA students", "Global", "Students only"]

    def test_other_department_student_is_excluded(self, client, users):
        assert self._titles(client, users["student_other_dept"]) == ["Global", "Students only"]

    def test_teacher_never_sees_student_targeted_notices(self, client, users):
        titles = self._titles(client, users["teacher"])
        assert "Students only" not in titles and "BCA students" not in titles
        assert "Teachers only" in titles

    @pytest.mark.security
    def test_a_student_cannot_widen_their_view(self, client, users):
        """all_notices is honoured for Faculty and Admin only."""
        wide = client.get("/api/notices?all_notices=true", headers=users["student"]).json()
        assert len(wide) == 4

    def test_admin_can_see_everything_explicitly(self, client, users):
        assert len(client.get("/api/notices?all_notices=true",
                              headers=users["admin"]).json()) == 5

    @pytest.mark.security
    def test_teacher_cannot_publish(self, client, users):
        response = client.post("/api/notices", headers=users["teacher"],
                               json={"title": "T", "body": "b"})
        assert response.status_code == 403

    def test_faculty_defaults_to_their_own_department(self, client, users):
        body = client.post("/api/notices", headers=users["faculty"],
                           json={"title": "Dept", "body": "b"}).json()
        assert body["target_dept"] == "BCA"

    @pytest.mark.security
    def test_faculty_cannot_target_another_department(self, client, users):
        response = client.post("/api/notices", headers=users["faculty"], json={
            "title": "Cross", "body": "b", "target_dept": "BCIS"})
        assert response.status_code == 403


# ═════════════════════════════════════════════════════════════════════════════
class TestLostFoundUploads:
    def _post(self, client, header, image=None, **overrides):
        data = {"type": "Found", "title": "Item", "description": "A described item",
                "category": "Electronics",
                "reported_date": dt.date.today().isoformat(), **overrides}
        files = {"image": image} if image else None
        return client.post("/api/lost-found", headers=header, data=data, files=files)

    def test_multipart_create_without_an_image(self, client, users):
        assert self._post(client, users["student"]).status_code == 201

    @pytest.mark.security
    def test_a_real_png_is_stored_under_a_uuid(self, client, users, png_bytes):
        response = self._post(client, users["student"],
                              image=("photo.png", png_bytes(), "image/png"))
        url = response.json()["item"]["image_url"]
        assert url.startswith("/static/images/")
        assert "photo" not in url          # the client's filename is discarded

    @pytest.mark.security
    def test_path_traversal_in_the_filename_is_neutralised(self, client, users, png_bytes):
        response = self._post(client, users["student"],
                              image=("../../../etc/passwd.png", png_bytes(), "image/png"))
        assert response.status_code == 201
        assert ".." not in response.json()["item"]["image_url"]

    @pytest.mark.security
    def test_content_masquerading_as_an_image_is_rejected(self, client, users):
        """A .png whose bytes say MZ is an executable, whatever the name claims."""
        response = self._post(client, users["student"],
                              image=("evil.png", b"MZ\x90\x00" + b"\x00" * 200, "image/png"))
        assert response.status_code == 400

    @pytest.mark.security
    def test_svg_is_rejected_as_a_stored_xss_vector(self, client, users):
        response = self._post(client, users["student"],
                              image=("x.svg", b"<svg onload=alert(1)>", "image/svg+xml"))
        assert response.status_code == 400

    @pytest.mark.security
    def test_oversized_upload_is_rejected(self, client, users, png_bytes):
        payload = png_bytes() + b"\x00" * (6 * 1024 * 1024)
        response = self._post(client, users["student"],
                              image=("big.png", payload, "image/png"))
        assert response.status_code == 413


class TestLostFoundMatching:
    def _post(self, client, header, item_type, title, description,
              category="Electronics", days_ago=0, location=None):
        data = {"type": item_type, "title": title, "description": description,
                "category": category,
                "reported_date": (dt.date.today() - dt.timedelta(days=days_ago)).isoformat()}
        if location:
            data["location"] = location
        return client.post("/api/lost-found", headers=header, data=data)

    def test_found_item_surfaces_the_matching_loss_report(self, client, users):
        self._post(client, users["student"], "Lost", "Black Casio calculator",
                   "Lost my black Casio calculator near the lab", location="Lab 203")
        response = self._post(client, users["student2"], "Found", "Casio calculator black",
                              "Found a black Casio calculator in Lab 203",
                              days_ago=1, location="Lab 203")
        body = response.json()
        assert body["match_count"] == 1
        assert body["suggested_matches"][0]["match_score"] > 60

    def test_the_window_boundary_is_inclusive_at_14_days(self, client, users):
        self._post(client, users["student"], "Lost", "Umbrella", "A blue umbrella",
                   category="Personal")
        response = self._post(client, users["student2"], "Found", "Umbrella found",
                              "Found a blue umbrella", category="Personal", days_ago=14)
        assert response.json()["match_count"] == 1

    def test_beyond_the_window_there_is_no_match(self, client, users):
        self._post(client, users["student"], "Lost", "Umbrella", "A blue umbrella",
                   category="Personal")
        response = self._post(client, users["student2"], "Found", "Umbrella found",
                              "Found a blue umbrella", category="Personal", days_ago=15)
        assert response.json()["match_count"] == 0

    def test_a_different_category_never_matches(self, client, users):
        self._post(client, users["student"], "Lost", "Calculator", "A calculator")
        response = self._post(client, users["student2"], "Found", "Scarf",
                              "A red scarf", category="Clothing")
        assert response.json()["match_count"] == 0

    def test_like_never_matches_like(self, client, users):
        self._post(client, users["student"], "Lost", "Calculator", "A black calculator")
        response = self._post(client, users["student2"], "Lost", "Calculator",
                              "A black calculator too")
        assert all(m["type"] == "Found" for m in response.json()["suggested_matches"])


# ═════════════════════════════════════════════════════════════════════════════
class TestAnalytics:
    @pytest.fixture
    def campus(self, client, users, subject, past_date):
        s = subject()
        # 3 present, 2 absent across two days -> 60% overall.
        client.post("/api/academics/attendance", headers=users["teacher"], json={
            "subject_id": s["subject_id"], "date": past_date(2),
            "records": [{"student_id": 1, "status": "Present"},
                        {"student_id": 2, "status": "Absent"}]})
        client.post("/api/academics/attendance", headers=users["teacher"], json={
            "subject_id": s["subject_id"], "date": past_date(1),
            "records": [{"student_id": 1, "status": "Present"},
                        {"student_id": 2, "status": "Present"},
                        {"student_id": 4, "status": "Absent"}]})
        return s

    def test_attendance_trends_are_computed_in_sql(self, client, users, campus):
        body = client.get("/api/analytics/attendance-trends?days=30",
                          headers=users["admin"]).json()
        assert (body["total_records"], body["total_present"]) == (5, 3)
        assert body["present_percentage"] == 60.0
        assert len(body["labels"]) == 2

    def test_dashboard_subject_totals_match_full_series_for_admin_and_faculty(self, client, users, campus):
        for role in ("admin", "faculty"):
            path = "/api/analytics/attendance-trends"
            full = client.get(path, headers=users[role]).json()
            compact = client.get(path + "?subject_points=false", headers=users[role]).json()
            assert full["by_subject"] and full["by_subject"][0]["points"]
            for row in full["by_subject"]:
                row["points"] = []
            assert compact == full

    def test_subject_series_are_padded_to_the_shared_axis(self, client, users, campus, subject):
        """A shorter series would silently misalign the chart."""
        body = client.get("/api/analytics/attendance-trends?days=30",
                          headers=users["admin"]).json()
        assert all(len(s["points"]) == len(body["labels"]) for s in body["by_subject"])

    def test_complaint_resolution_counts_by_status(self, client, users):
        for title in ("A", "B"):
            client.post("/api/complaints", headers=users["student"], json={
                "category": "Other", "title": title, "description": "described"})
        client.put("/api/complaints/1/status", headers=users["faculty"],
                   json={"status": "Resolved", "resolution_note": "done"})
        body = client.get("/api/analytics/complaint-resolution",
                          headers=users["admin"]).json()
        assert (body["pending"], body["resolved"]) == (1, 1)
        assert body["labels"] == ["Pending", "In Progress", "Resolved"]
        assert body["counts"] == [1.0, 0.0, 1.0]

    def test_resolution_turnaround_is_positive(self, client, users):
        """Guards the clock bug: a mixed-timezone stamp produced a negative mean."""
        client.post("/api/complaints", headers=users["student"], json={
            "category": "Other", "title": "T", "description": "described"})
        client.put("/api/complaints/1/status", headers=users["faculty"],
                   json={"status": "Resolved", "resolution_note": "done"})
        body = client.get("/api/analytics/complaint-resolution",
                          headers=users["admin"]).json()
        assert body["avg_resolution_hours"] is not None
        assert body["avg_resolution_hours"] >= 0

    def test_event_participation_keeps_empty_events(self, client, users, future_datetime):
        """An outer join: 0% turnout is a finding, not missing data."""
        client.post("/api/events", headers=users["faculty"], json={
            "title": "Empty", "event_date": future_datetime(),
            "venue": "Lab", "capacity": 5})
        body = client.get("/api/analytics/event-participation",
                          headers=users["admin"]).json()
        assert any(row["registrations"] == 0 for row in body["by_event"])

    @pytest.mark.security
    def test_students_cannot_read_analytics(self, client, users):
        assert client.get("/api/analytics/attendance-trends",
                          headers=users["student"]).status_code == 403

    @pytest.mark.security
    def test_faculty_attendance_trends_confined_to_their_department(
        self, client, users, subject, past_date
    ):
        bca = subject(code="CMP301", department="BCA")
        bcis = subject(code="CMP302", department="BCIS", teacher_id=5)
        client.post("/api/academics/attendance", headers=users["teacher"], json={
            "subject_id": bca["subject_id"], "date": past_date(),
            "records": [{"student_id": 1, "status": "Present"}]})
        client.post("/api/academics/attendance", headers=users["teacher_other"], json={
            "subject_id": bcis["subject_id"], "date": past_date(),
            "records": [{"student_id": 3, "status": "Present"}]})

        body = client.get("/api/analytics/attendance-trends?days=30",
                          headers=users["faculty"]).json()
        assert body["total_records"] == 1
        assert [s["subject_code"] for s in body["by_subject"]] == ["CMP301"]

    @pytest.mark.security
    def test_faculty_cannot_request_another_departments_attendance_trends(self, client, users):
        response = client.get("/api/analytics/attendance-trends?department=BCIS",
                              headers=users["faculty"])
        assert response.status_code == 403

    @pytest.mark.security
    def test_faculty_complaint_resolution_confined_to_their_department(self, client, users):
        client.post("/api/complaints", headers=users["student"], json={
            "category": "Other", "title": "BCA issue", "description": "described"})
        client.post("/api/complaints", headers=users["student_other_dept"], json={
            "category": "Other", "title": "BCIS issue", "description": "described"})

        assert client.get("/api/analytics/complaint-resolution",
                          headers=users["faculty"]).json()["total"] == 1
        assert client.get("/api/analytics/complaint-resolution",
                          headers=users["admin"]).json()["total"] == 2

    def test_faculty_hitting_the_admin_route_gets_the_department_scoped_view(self, client, users):
        """
        The Admin dashboard page is reachable by Faculty in the frontend nav,
        so the scoping has to live in the route itself.
        """
        direct = client.get("/api/analytics/faculty", headers=users["faculty"]).json()
        via_admin_route = client.get("/api/analytics/admin", headers=users["faculty"]).json()
        assert via_admin_route == direct

    @pytest.mark.security
    def test_faculty_system_summary_is_department_scoped(self, client, users):
        """student1, student2 and student_other_sem are BCA; student3 is BCIS."""
        faculty_body = client.get("/api/analytics/system-summary", headers=users["faculty"]).json()
        admin_body = client.get("/api/analytics/system-summary", headers=users["admin"]).json()
        assert faculty_body["total_students"] == 3
        assert faculty_body["total_events"] == 0
        assert admin_body["total_students"] > faculty_body["total_students"]

    @pytest.mark.security
    def test_a_faculty_account_with_no_department_fails_closed(self, client, register, auth_header):
        register("unscoped-faculty@test.np", "Faculty")
        header = auth_header("unscoped-faculty@test.np")
        assert client.get("/api/analytics/attendance-trends", headers=header).status_code == 400
        assert client.get("/api/analytics/complaint-resolution", headers=header).status_code == 400
        assert client.get("/api/analytics/system-summary", headers=header).status_code == 400


class TestReports:
    def test_system_summary_is_a_pdf_download(self, client, users):
        response = client.get("/api/reports/system-summary", headers=users["admin"])
        assert response.status_code == 200
        assert response.content[:4] == b"%PDF"
        assert "attachment" in response.headers["content-disposition"]

    @pytest.mark.security
    @pytest.mark.parametrize("role,expected", [("faculty", 403), ("student", 403)])
    def test_system_summary_is_admin_only(self, client, users, role, expected):
        assert client.get("/api/reports/system-summary",
                          headers=users[role]).status_code == expected

    @pytest.mark.security
    def test_attendance_report_is_confined_to_the_callers_department(
        self, client, users, subject, past_date
    ):
        """
        Both PDFs are downloaded successfully — the point is that the BCA
        Faculty's report cannot include the BCIS row, so its table (and
        therefore its byte size) must come out strictly smaller than Admin's.
        """
        bca = subject(code="CMP401", department="BCA")
        bcis = subject(code="CMP402", department="BCIS", teacher_id=5)
        client.post("/api/academics/attendance", headers=users["teacher"], json={
            "subject_id": bca["subject_id"], "date": past_date(),
            "records": [{"student_id": 1, "status": "Present"}]})
        client.post("/api/academics/attendance", headers=users["teacher_other"], json={
            "subject_id": bcis["subject_id"], "date": past_date(),
            "records": [{"student_id": 3, "status": "Present"}]})

        faculty_pdf = client.get("/api/reports/attendance", headers=users["faculty"])
        admin_pdf = client.get("/api/reports/attendance", headers=users["admin"])
        assert faculty_pdf.status_code == admin_pdf.status_code == 200
        assert len(faculty_pdf.content) < len(admin_pdf.content)

    @pytest.mark.security
    def test_complaints_report_is_confined_to_the_callers_department(self, client, users):
        client.post("/api/complaints", headers=users["student"], json={
            "category": "Other", "title": "BCA issue", "description": "described"})
        client.post("/api/complaints", headers=users["student_other_dept"], json={
            "category": "Other", "title": "BCIS issue", "description": "described"})

        faculty_pdf = client.get("/api/reports/complaints", headers=users["faculty"])
        admin_pdf = client.get("/api/reports/complaints", headers=users["admin"])
        assert faculty_pdf.status_code == admin_pdf.status_code == 200
        assert len(faculty_pdf.content) < len(admin_pdf.content)


# ═════════════════════════════════════════════════════════════════════════════
class TestAuditTrail:
    def _count(self, db):
        from app.models import AuditLog
        return db.query(AuditLog).count()

    def test_reads_are_not_audited(self, client, users, db):
        before = self._count(db)
        client.get("/api/notices", headers=users["student"])
        assert self._count(db) == before

    def test_a_mutation_is_audited_exactly_once(self, client, users, db):
        """The interceptor must not duplicate what a router already recorded."""
        before = self._count(db)
        client.post("/api/complaints", headers=users["student"], json={
            "category": "Other", "title": "Audited", "description": "described"})
        assert self._count(db) == before + 1

    def test_an_uninstrumented_route_is_still_captured(self, client, users, db):
        before = self._count(db)
        client.put("/api/users/me/profile", headers=users["student"],
                   json={"phone": "9800000000"})
        assert self._count(db) == before + 1

    @pytest.mark.security
    def test_a_rejected_attempt_is_recorded_with_its_status(self, client, users, db):
        from app.models import AuditLog
        client.post("/api/notices", headers=users["student"],
                    json={"title": "no", "body": "b"})
        entry = db.query(AuditLog).order_by(AuditLog.log_id.desc()).first()
        assert entry.status_code == 403

    @pytest.mark.security
    def test_an_anonymous_mutation_is_recorded(self, client, users, db):
        from app.models import AuditLog
        client.delete("/api/users/1")
        entry = db.query(AuditLog).order_by(AuditLog.log_id.desc()).first()
        assert entry.user_id is None and entry.status_code == 401

    @pytest.mark.security
    def test_credentials_never_reach_the_trail(self, client, users, db):
        from app.models import AuditLog
        from tests.conftest import PASSWORD
        client.post("/api/auth/login",
                    json={"email": "student1@test.np", "password": PASSWORD})
        for entry in db.query(AuditLog).all():
            assert PASSWORD not in str(entry.__dict__)

    @pytest.mark.security
    def test_the_trail_is_admin_only(self, client, users):
        for role in ("faculty", "teacher", "student"):
            assert client.get("/api/admin/audit-logs",
                              headers=users[role]).status_code == 403
        assert client.get("/api/admin/audit-logs", headers=users["admin"]).status_code == 200

    def test_pagination_reports_a_separate_total(self, client, users):
        """A capped page cannot otherwise distinguish 50 rows from 50 of 12,000."""
        body = client.get("/api/admin/audit-logs?limit=2", headers=users["admin"]).json()
        assert body["total"] >= body["returned"]
        assert set(body) >= {"total", "limit", "offset", "returned", "has_more", "items"}

    def test_pages_do_not_overlap(self, client, users):
        first = client.get("/api/admin/audit-logs?limit=3&offset=0",
                           headers=users["admin"]).json()
        second = client.get("/api/admin/audit-logs?limit=3&offset=3",
                            headers=users["admin"]).json()
        assert {i["log_id"] for i in first["items"]}.isdisjoint(
            {i["log_id"] for i in second["items"]})

    def test_audit_failure_cannot_break_a_request(self, client, users, monkeypatch):
        """A system that refuses to serve because it cannot log is worse."""
        import app.core.audit as audit_module

        def _explode(self, *args, **kwargs):
            raise RuntimeError("audit database unavailable")

        monkeypatch.setattr(audit_module.AuditMiddleware, "_record", _explode)
        response = client.post("/api/complaints", headers=users["student"], json={
            "category": "Other", "title": "Still works", "description": "described"})
        assert response.status_code == 201


# ═════════════════════════════════════════════════════════════════════════════
@pytest.mark.security
class TestConfigurationGuards:
    """Production must refuse to start in an unsafe configuration."""

    def _settings(self, **overrides):
        from app.core.config import Settings
        base = {"DEBUG": False, "SECRET_KEY": "a" * 64, "CORS_ORIGINS": "http://localhost"}
        return Settings(**{**base, **overrides})

    def test_placeholder_secret_refuses_to_boot(self):
        with pytest.raises(Exception, match="placeholder"):
            self._settings(SECRET_KEY="CHANGE_ME_generate_a_real_key")

    def test_short_secret_refuses_to_boot(self):
        with pytest.raises(Exception, match="too short"):
            self._settings(SECRET_KEY="shortkey1234")

    def test_wildcard_cors_refuses_to_boot(self):
        with pytest.raises(Exception, match="wildcard"):
            self._settings(CORS_ORIGINS="*")

    def test_development_generates_an_ephemeral_key_instead(self):
        settings = self._settings(DEBUG=True, SECRET_KEY="CHANGE_ME")
        assert len(settings.SECRET_KEY) > 32
        assert not settings.SECRET_KEY.startswith("CHANGE_ME")

    def test_a_valid_production_configuration_is_accepted(self):
        assert self._settings().is_production is True


class TestHealthProbes:
    def test_liveness_does_not_touch_the_database(self, client):
        assert client.get("/health").json()["status"] == "healthy"

    def test_readiness_reports_the_database(self, client):
        body = client.get("/health/ready").json()
        assert body["checks"]["database"] == "up"

    def test_errors_carry_a_request_id(self, client):
        """So a user can quote something specific when reporting a problem."""
        response = client.get("/api/auth/me")
        assert response.status_code == 401
        assert "X-Request-ID" in response.headers
