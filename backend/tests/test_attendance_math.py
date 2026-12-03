"""
Attendance headroom arithmetic.

These numbers decide whether a student is told they may skip a lecture, so the
boundaries matter more than the typical cases. Every test below sits on or
beside a boundary.
"""

import pytest

from app.utils.attendance_math import (
    classes_can_miss,
    classes_must_attend,
    eligibility_note,
)

THRESHOLD = 75


class TestClassesCanMiss:
    @pytest.mark.parametrize("attended,held,expected", [
        (20, 20, 6),    # 100%   -> 20/26 = 76.9% ok, 20/27 = 74.1% not
        (15, 20, 0),    # exactly 75% -> any miss drops below
        (16, 20, 1),    # 80%    -> 16/21 = 76.2% ok, 16/22 = 72.7% not
        (30, 36, 4),    # 83.3%  -> 30/40 = 75.0% ok, 30/41 = 73.2% not
        (14, 20, 0),    # already below the line
        (0, 10, 0),     # attended nothing
    ])
    def test_headroom(self, attended, held, expected):
        assert classes_can_miss(attended, held, THRESHOLD) == expected

    def test_the_answer_is_actually_safe(self):
        """Taking the full allowance must leave the student at or above the line."""
        for attended in range(1, 60):
            for held in range(attended, 60):
                spare = classes_can_miss(attended, held, THRESHOLD)
                if spare == 0:
                    continue
                # Using the whole allowance stays eligible ...
                assert attended / (held + spare) * 100 >= THRESHOLD, \
                    f"{attended}/{held} + {spare} fell below"
                # ... and one more does not.
                assert attended / (held + spare + 1) * 100 < THRESHOLD, \
                    f"{attended}/{held} could have missed more than {spare}"

    def test_never_negative(self):
        assert classes_can_miss(1, 100, THRESHOLD) == 0

    def test_no_classes_held(self):
        assert classes_can_miss(0, 0, THRESHOLD) == 0


class TestClassesMustAttend:
    @pytest.mark.parametrize("attended,held,expected", [
        (14, 20, 4),    # 70%   -> 18/24 = 75.0% exactly
        (15, 20, 0),    # already at the line
        (18, 20, 0),    # comfortably above
        (0, 4, 12),     # 0%    -> 12/16 = 75.0%
        (10, 20, 20),   # 50%   -> 30/40 = 75.0%
    ])
    def test_recovery(self, attended, held, expected):
        assert classes_must_attend(attended, held, THRESHOLD) == expected

    def test_the_answer_actually_recovers(self):
        """Attending the stated number must land at or above the line."""
        for attended in range(0, 40):
            for held in range(attended, 40):
                if held == 0:
                    continue
                needed = classes_must_attend(attended, held, THRESHOLD)
                if needed == 0:
                    assert attended / held * 100 >= THRESHOLD
                    continue
                assert (attended + needed) / (held + needed) * 100 >= THRESHOLD, \
                    f"{attended}/{held} + {needed} still below"
                # And it is the smallest such number.
                if needed > 1:
                    assert (attended + needed - 1) / (held + needed - 1) * 100 < THRESHOLD

    def test_unreachable_threshold_does_not_crash(self):
        """A 100% threshold is unrecoverable, but must not raise on a dashboard."""
        assert classes_must_attend(9, 10, 100) == 0


class TestEligibilityNote:
    def test_speaks_in_classes_not_percentages(self):
        """A percentage is not actionable; a number of classes is."""
        note = eligibility_note(20, 20, THRESHOLD)
        assert "6 more classes" in note
        assert "%" not in note.replace(f"{THRESHOLD}%", "")

    def test_singular_reads_correctly(self):
        assert "1 more class" in eligibility_note(16, 20, THRESHOLD)

    def test_warns_when_exactly_on_the_line(self):
        assert "missing even one more" in eligibility_note(15, 20, THRESHOLD)

    def test_tells_a_failing_student_what_to_do(self):
        note = eligibility_note(14, 20, THRESHOLD)
        assert "Attend the next 4 classes" in note

    def test_handles_no_data(self):
        assert eligibility_note(0, 0, THRESHOLD) == "No classes recorded yet."


class TestExposedThroughTheApi:
    def test_summary_carries_the_headroom(self, client, users, subject, past_date):
        """The dashboard must not have to recompute this itself."""
        s = subject()
        for offset in range(1, 5):
            client.post("/api/academics/attendance", headers=users["teacher"], json={
                "subject_id": s["subject_id"], "date": past_date(offset),
                "records": [{"student_id": 1, "status": "Present"}]})

        summary = client.get("/api/academics/attendance/summary",
                             headers=users["student"]).json()[0]
        assert summary["attended"] == 4 and summary["total_classes"] == 4
        assert summary["can_miss"] == 1        # 4/5 = 80% ok, 4/6 = 66.7% not
        assert summary["must_attend"] == 0
        assert "1 more class" in summary["note"]

    def test_timeseries_carries_it_too(self, client, users, subject, past_date):
        s = subject()
        client.post("/api/academics/attendance", headers=users["teacher"], json={
            "subject_id": s["subject_id"], "date": past_date(1),
            "records": [{"student_id": 1, "status": "Absent"}]})

        series = client.get("/api/academics/attendance/student/1",
                            headers=users["student"]).json()["by_subject"][0]
        assert series["below_threshold"] is True
        assert series["must_attend"] == 3      # 0/1 -> 3/4 = 75%
        assert "Attend the next 3" in series["note"]
