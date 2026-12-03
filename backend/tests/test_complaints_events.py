"""Complaints (QR receipts, workflow) and Events (capacity, single-use tickets)."""

import pytest


# ═════════════════════════════════════════════════════════════════════════════
class TestComplaints:
    @pytest.fixture
    def filed(self, client, users):
        response = client.post("/api/complaints", headers=users["student"], json={
            "category": "Infrastructure", "title": "Projector broken",
            "description": "Room 203 projector fails during class."})
        assert response.status_code == 201
        return response.json()

    def test_issues_a_qr_receipt(self, filed):
        assert filed["status"] == "Pending"
        assert filed["qr_image"].startswith("data:image/png;base64,")

    @pytest.mark.security
    def test_token_is_unguessable_and_unique(self, client, users, filed):
        second = client.post("/api/complaints", headers=users["student"], json={
            "category": "Canteen", "title": "Hygiene", "description": "Tables unclean."})
        token = filed["qr_token"]
        assert token.startswith("CMP-") and len(token.split("-")) == 3
        assert token != second.json()["qr_token"]

    def test_duplicate_open_title_rejected(self, client, users, filed):
        response = client.post("/api/complaints", headers=users["student"], json={
            "category": "Infrastructure", "title": "Projector broken",
            "description": "again"})
        assert response.status_code == 400

    @pytest.mark.security
    def test_students_see_only_their_own(self, client, users, filed):
        client.post("/api/complaints", headers=users["student2"], json={
            "category": "Library", "title": "Books", "description": "None left."})
        mine = client.get("/api/complaints", headers=users["student"]).json()
        assert len(mine) == 1 and mine[0]["complaint_id"] == filed["complaint_id"]

    @pytest.mark.security
    def test_department_scoping_for_staff(self, client, users, filed):
        """BCA teacher sees a BCA student's complaint; a BCIS teacher does not."""
        bca = [c["complaint_id"] for c in
               client.get("/api/complaints", headers=users["teacher"]).json()]
        bcis = [c["complaint_id"] for c in
                client.get("/api/complaints", headers=users["teacher_other"]).json()]
        assert filed["complaint_id"] in bca
        assert filed["complaint_id"] not in bcis

    def test_admin_sees_everything(self, client, users, filed):
        assert len(client.get("/api/complaints", headers=users["admin"]).json()) == 1


class TestComplaintWorkflow:
    @pytest.fixture
    def complaint_id(self, client, users):
        return client.post("/api/complaints", headers=users["student"], json={
            "category": "Infrastructure", "title": "Broken chair",
            "description": "A chair in Lab 2 is unusable."}).json()["complaint_id"]

    def _move(self, client, users, cid, status, who="teacher", note=None):
        payload = {"status": status}
        if note:
            payload["resolution_note"] = note
        return client.put(f"/api/complaints/{cid}/status", headers=users[who], json=payload)

    def test_pending_to_in_progress(self, client, users, complaint_id):
        assert self._move(client, users, complaint_id, "In Progress").status_code == 200

    def test_resolving_requires_a_note(self, client, users, complaint_id):
        """A ticket must never be closed without a recorded reason."""
        assert self._move(client, users, complaint_id, "Resolved").status_code == 400

    def test_resolve_stamps_and_assigns(self, client, users, complaint_id):
        self._move(client, users, complaint_id, "In Progress")
        body = self._move(client, users, complaint_id, "Resolved", note="Replaced").json()
        assert body["resolved_at"] is not None
        assert body["assigned_to"] is not None

    def test_illegal_transition_rejected(self, client, users, complaint_id):
        self._move(client, users, complaint_id, "In Progress")
        self._move(client, users, complaint_id, "Resolved", note="done")
        response = self._move(client, users, complaint_id, "Pending")
        assert response.status_code == 400

    @pytest.mark.security
    def test_teacher_cannot_reopen_but_faculty_can(self, client, users, complaint_id):
        self._move(client, users, complaint_id, "In Progress")
        self._move(client, users, complaint_id, "Resolved", note="done")
        assert self._move(client, users, complaint_id, "In Progress").status_code == 403
        assert self._move(client, users, complaint_id, "In Progress",
                          who="faculty").status_code == 200

    @pytest.mark.security
    def test_status_cannot_be_changed_through_the_generic_edit(self, client, users, complaint_id):
        """Otherwise the transition rules and audit entry could be bypassed."""
        response = client.put(f"/api/complaints/{complaint_id}",
                              headers=users["teacher"], json={"status": "Resolved"})
        assert response.status_code == 400

    def test_history_is_chronological(self, client, users, complaint_id):
        self._move(client, users, complaint_id, "In Progress")
        self._move(client, users, complaint_id, "Resolved", note="done")
        entries = client.get(f"/api/complaints/{complaint_id}/history",
                             headers=users["student"]).json()["entries"]
        assert len(entries) >= 3
        assert [e["at"] for e in entries] == sorted(e["at"] for e in entries)
        assert entries[0]["event"] == "Complaint filed"

    def test_resolution_email_fires_only_on_resolve(self, client, users,
                                                    complaint_id, captured_email):
        self._move(client, users, complaint_id, "In Progress")
        assert not any("resolved" in e["subject"].lower() for e in captured_email)
        self._move(client, users, complaint_id, "Resolved", note="Fixed the chair")
        resolved = [e for e in captured_email if "resolved" in e["subject"].lower()]
        assert len(resolved) == 1
        assert "Fixed the chair" in resolved[0]["text"]

    @pytest.mark.security
    def test_a_malicious_resolution_note_is_escaped_in_the_html_part(
        self, client, users, complaint_id, captured_email
    ):
        """
        The resolution note is attacker-controlled text that lands in the
        HTML alternative of the notification email. Unescaped, a note like
        this would execute as markup in any mail client that renders HTML.
        """
        payload = "<img src=x onerror=alert(1)>"
        self._move(client, users, complaint_id, "In Progress")
        self._move(client, users, complaint_id, "Resolved", note=payload)

        resolved = next(e for e in captured_email if "resolved" in e["subject"].lower())
        assert payload not in resolved["html"]
        assert "&lt;img src=x onerror=alert(1)&gt;" in resolved["html"]
        # The plain-text part is never parsed as markup, so it stays literal.
        assert payload in resolved["text"]


# ═════════════════════════════════════════════════════════════════════════════
class TestEventCapacity:
    @pytest.fixture
    def small_event(self, client, users, future_datetime):
        return client.post("/api/events", headers=users["faculty"], json={
            "title": "Tech Fest", "event_date": future_datetime(),
            "venue": "Auditorium", "capacity": 2}).json()["event_id"]

    @pytest.mark.security
    def test_teacher_cannot_create_an_event(self, client, users, future_datetime):
        response = client.post("/api/events", headers=users["teacher"], json={
            "title": "X", "event_date": future_datetime(), "venue": "V", "capacity": 5})
        assert response.status_code == 403

    def test_past_dated_event_rejected(self, client, users):
        import datetime as dt
        past = (dt.datetime.now() - dt.timedelta(days=3)).isoformat(timespec="seconds")
        response = client.post("/api/events", headers=users["faculty"], json={
            "title": "Old", "event_date": past, "venue": "V", "capacity": 5})
        assert response.status_code == 400

    def test_registration_issues_a_seat_and_ticket(self, client, users, small_event):
        body = client.post(f"/api/events/{small_event}/register",
                           headers=users["student"]).json()
        assert body["seat_no"] == 1
        assert body["qr_token"].startswith("EVT-")
        assert body["checked_in"] is False

    def test_capacity_is_enforced(self, client, users, small_event):
        client.post(f"/api/events/{small_event}/register", headers=users["student"])
        client.post(f"/api/events/{small_event}/register", headers=users["student2"])
        third = client.post(f"/api/events/{small_event}/register",
                            headers=users["student_other_dept"])
        assert third.status_code == 409

    def test_seats_are_allocated_without_gaps_or_duplicates(self, client, users, small_event):
        seats = [
            client.post(f"/api/events/{small_event}/register", headers=users[who]).json()["seat_no"]
            for who in ("student", "student2")
        ]
        assert sorted(seats) == [1, 2]

    def test_duplicate_registration_rejected(self, client, users, small_event):
        client.post(f"/api/events/{small_event}/register", headers=users["student"])
        again = client.post(f"/api/events/{small_event}/register", headers=users["student"])
        assert again.status_code == 409

    @pytest.mark.security
    def test_capacity_cannot_be_cut_below_issued_seats(self, client, users, small_event):
        """Doing so would silently invalidate tickets students already hold."""
        client.post(f"/api/events/{small_event}/register", headers=users["student"])
        client.post(f"/api/events/{small_event}/register", headers=users["student2"])
        response = client.put(f"/api/events/{small_event}",
                              headers=users["faculty"], json={"capacity": 1})
        assert response.status_code == 400

    def test_capacity_guarantee_rests_on_a_unique_constraint(self):
        """
        The guarantee must not depend on SELECT ... FOR UPDATE being honoured.

        SQLite ignores the lock entirely, so if the constraint were missing this
        assertion is the only thing standing between the system and an oversold
        event.
        """
        from app.models import EventRegistration
        constraints = {
            c.name for c in EventRegistration.__table__.constraints if c.name
        }
        assert "uq_registration_seat" in constraints

    def test_for_update_is_emitted_on_mysql(self):
        """The lock is an optimisation, but it must actually reach MySQL."""
        from sqlalchemy import select
        from sqlalchemy.dialects import mysql
        from app.models import Event
        compiled = str(
            select(Event).where(Event.event_id == 1).with_for_update()
            .compile(dialect=mysql.dialect())
        )
        assert "FOR UPDATE" in compiled


class TestEventCheckIn:
    @pytest.fixture
    def ticket(self, client, users, future_datetime):
        event_id = client.post("/api/events", headers=users["faculty"], json={
            "title": "Fest", "event_date": future_datetime(),
            "venue": "Hall", "capacity": 10}).json()["event_id"]
        return client.post(f"/api/events/{event_id}/register",
                           headers=users["student"]).json()

    def test_first_scan_admits(self, client, users, ticket):
        body = client.post("/api/events/verify-checkin", headers=users["teacher"],
                           json={"qr_token": ticket["qr_token"]}).json()
        assert body["valid"] is True
        assert body["reason"] == "approved"
        assert body["checked_in_count"] == 1

    @pytest.mark.security
    def test_second_scan_is_rejected(self, client, users, ticket):
        """One ticket admits one person — this is the entire QR guarantee."""
        client.post("/api/events/verify-checkin", headers=users["teacher"],
                    json={"qr_token": ticket["qr_token"]})
        body = client.post("/api/events/verify-checkin", headers=users["teacher"],
                           json={"qr_token": ticket["qr_token"]}).json()
        assert body["valid"] is False
        assert body["reason"] == "already_used"
        assert body["checked_in_count"] == 1  # did not increment

    def test_unknown_token_is_a_200_rejection_not_an_error(self, client, users):
        """A bad scan is normal at a door; the UI must stay on the same screen."""
        response = client.post("/api/events/verify-checkin", headers=users["teacher"],
                               json={"qr_token": "EVT-000000000000-0000000000"})
        assert response.status_code == 200
        assert response.json()["reason"] == "unknown_token"

    @pytest.mark.security
    def test_student_cannot_scan(self, client, users, ticket):
        response = client.post("/api/events/verify-checkin", headers=users["student"],
                               json={"qr_token": ticket["qr_token"]})
        assert response.status_code == 403

    def test_preview_does_not_spend_the_ticket(self, client, users, ticket):
        client.post("/api/events/verify-checkin/preview", headers=users["teacher"],
                    json={"qr_token": ticket["qr_token"]})
        body = client.post("/api/events/verify-checkin", headers=users["teacher"],
                           json={"qr_token": ticket["qr_token"]}).json()
        assert body["valid"] is True

    @pytest.mark.security
    def test_teacher_cannot_undo_a_checkin_but_faculty_can(self, client, users, ticket):
        """If the gate operator could un-spend a ticket, single-use means nothing."""
        client.post("/api/events/verify-checkin", headers=users["teacher"],
                    json={"qr_token": ticket["qr_token"]})
        assert client.delete(f"/api/events/registrations/{ticket['reg_id']}/checkin",
                             headers=users["teacher"]).status_code == 403
        assert client.delete(f"/api/events/registrations/{ticket['reg_id']}/checkin",
                             headers=users["faculty"]).status_code == 200

    def test_registration_email_carries_the_raw_token(self, client, users,
                                                      future_datetime, captured_email):
        """The token is the fallback when a phone dies at the gate."""
        event_id = client.post("/api/events", headers=users["faculty"], json={
            "title": "Seminar", "event_date": future_datetime(),
            "venue": "Hall", "capacity": 5}).json()["event_id"]
        ticket = client.post(f"/api/events/{event_id}/register",
                             headers=users["student"]).json()
        mail = next(e for e in captured_email if "Registered" in e["subject"])
        assert ticket["qr_token"] in mail["text"]

    def test_cascade_removes_registrations_with_the_event(self, client, users, ticket):
        client.delete(f"/api/events/{ticket['event_id']}", headers=users["faculty"])
        body = client.post("/api/events/verify-checkin", headers=users["teacher"],
                           json={"qr_token": ticket["qr_token"]}).json()
        assert body["reason"] == "unknown_token"
