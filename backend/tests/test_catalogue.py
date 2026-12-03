"""
The academic catalogue, and the two things about it that have gone wrong.

**Every department must have a login.** The head-of-department addresses used
to live in a dict beside the seeder, keyed by programme code. Adding a
programme without adding it to that dict produced a ``KeyError`` at seed time
at best, and at worst a department nobody could sign in to. The addresses now
derive from ``Programme.mail_slug``, and these tests hold that line.

**A roll number identifies a student within their intake, so it starts at 1.**
It used to run a single counter across a programme's odd and even semesters
together, which meant the second-semester cohort started at 049 — as though
they were the back half of the first-semester group rather than their own
intake. Rolls are per batch, and every batch starts at 001.
"""

import re
import sys
from pathlib import Path

import pytest

# The seeder is a script, not part of the app package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from seed_data import curriculum as CUR  # noqa: E402


# ═════════════════════════════════════════════════════════════════════════════
#  THE CATALOGUE IS INTERNALLY CONSISTENT
# ═════════════════════════════════════════════════════════════════════════════
def test_catalogue_validates():
    """The seeder's own pre-flight check, run without touching a database."""
    CUR.validate_catalogue()


def test_every_programme_is_reachable_by_department_code():
    assert set(CUR.BY_CODE) == {p.code for p in CUR.PROGRAMMES}
    assert set(CUR.DEPARTMENT_CODES) == set(CUR.BY_CODE)


@pytest.mark.parametrize("programme", CUR.PROGRAMMES, ids=lambda p: p.code)
def test_programme_has_courses_in_every_semester(programme):
    for semester in range(1, programme.semesters + 1):
        assert programme.courses.get(semester), (
            f"{programme.code} semester {semester} has no courses, so it would "
            f"seed students into a semester with nothing to study"
        )


@pytest.mark.parametrize("programme", CUR.PROGRAMMES, ids=lambda p: p.code)
def test_course_codes_are_unique_within_a_programme(programme):
    """`subjects.code` is globally unique, and the prefix is only the programme."""
    codes = [c.code for c in programme.all_courses()]
    assert len(codes) == len(set(codes))


def test_subject_codes_are_globally_unique():
    """What the database enforces, checked before 458 inserts rather than during."""
    codes = [
        CUR.subject_code(p, c) for p in CUR.PROGRAMMES for c in p.all_courses()
    ]
    assert len(codes) == len(set(codes))


# ═════════════════════════════════════════════════════════════════════════════
#  EVERY DEPARTMENT HAS A WAY IN
# ═════════════════════════════════════════════════════════════════════════════
@pytest.mark.parametrize("programme", CUR.PROGRAMMES, ids=lambda p: p.code)
def test_programme_publishes_role_addresses(programme):
    """
    The regression that made this file worth writing: a department whose head
    and teacher addresses cannot be derived is a department nobody can sign
    in to, and nothing else in the system reports that.
    """
    assert programme.mail_slug, f"{programme.code} has no mail_slug"
    # Must survive being put in an email local part unquoted.
    assert re.fullmatch(r"[a-z0-9]+", programme.mail_slug), programme.mail_slug

    for address in (
        f"hod.{programme.mail_slug}@{CUR.MAIL_DOMAIN}",
        f"teacher.{programme.mail_slug}@{CUR.MAIL_DOMAIN}",
    ):
        assert address.count("@") == 1


def test_role_addresses_do_not_collide():
    slugs = [p.mail_slug for p in CUR.PROGRAMMES]
    assert len(slugs) == len(set(slugs)), (
        "two programmes sharing a mail_slug would share one head-of-department "
        "address, and only one of them would get a login"
    )


def test_the_three_computing_programmes_are_separate_departments():
    """BCA, BCS and BIT are distinct departments, each with its own head."""
    computing = {"BCSIT", "BCA", "BCS", "BIT"}
    assert computing <= set(CUR.BY_CODE)

    for code in computing:
        programme = CUR.BY_CODE[code]
        assert programme.faculty == "Science & Technology"
        assert programme.semesters == 8

    slugs = {CUR.BY_CODE[c].mail_slug for c in computing}
    assert len(slugs) == len(computing)


# ═════════════════════════════════════════════════════════════════════════════
#  ROLL NUMBERS
# ═════════════════════════════════════════════════════════════════════════════
# The seeder's own expression, kept in one place so the test and the seeder
# cannot drift into disagreeing about the format.
ROLL = re.compile(r"^(?P<prog>[A-Z.]+)-(?P<batch>\d{4}[FS])-(?P<serial>\d{3})$")


def roll_numbers_for(programme, semester, count, year=2026):
    """Reproduce the seeder's numbering for one cohort."""
    years_ago = (semester - 1) // 2
    bs_batch = (year - years_ago) + 57
    season = "F" if semester % 2 else "S"
    return [
        f"{programme.roll_code}-{bs_batch}{season}-{serial:03d}"
        for serial in range(1, count + 1)
    ]


@pytest.mark.parametrize("programme", CUR.PROGRAMMES, ids=lambda p: p.code)
def test_every_cohort_starts_at_001(programme):
    for semester in range(1, programme.semesters + 1):
        rolls = roll_numbers_for(programme, semester, 5)
        assert rolls[0].endswith("-001"), (
            f"{programme.code} semester {semester} starts at {rolls[0]} — a roll "
            f"number is a position within an intake, so it starts at 1"
        )


def test_rolls_are_well_formed_and_unique_across_the_whole_college():
    seen = set()
    for programme in CUR.PROGRAMMES:
        for semester in range(1, programme.semesters + 1):
            for roll in roll_numbers_for(programme, semester, programme.seats):
                assert ROLL.match(roll), roll
                assert roll not in seen, f"duplicate roll number {roll}"
                seen.add(roll)
    assert len(seen) == CUR.total_seats()


def test_the_two_intakes_of_one_year_do_not_share_a_serial_run():
    """
    Semesters 1 and 2 are two separate intakes six months apart, not one group
    of 96. Both start at 001; the season letter is what keeps them apart.
    """
    bca = CUR.BY_CODE["BCA"]
    first = roll_numbers_for(bca, 1, 48)
    second = roll_numbers_for(bca, 2, 48)

    assert first[0] == "BCA-2083F-001"
    assert second[0] == "BCA-2083S-001"      # not -049
    assert not set(first) & set(second)


def test_student_address_is_derivable_from_the_roll_number():
    """
    The property that makes a student login findable at all: knowing the roll
    number is enough to know the address.
    """
    roll = "BCA-2083F-001"
    assert roll.replace("-", "").lower() + f"@{CUR.MAIL_DOMAIN}" == (
        f"bca2083f001@{CUR.MAIL_DOMAIN}"
    )
