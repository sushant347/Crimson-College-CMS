"""
Reference data for the demonstration seeder.

Split out of ``seed_db.py`` because it is *data*, not logic: the curriculum of
eight degree programmes and the Nepali name and place pools that make the
generated records look like Crimson College of Technology rather than like a
test fixture. Keeping it separate means the seeding logic stays readable and
the catalogue can be corrected against the published syllabus without touching
any code.

    curriculum — programmes, semesters, courses, codes and credits
    nepali     — names, districts, phone prefixes, venues, notice and
                 complaint copy
"""

from . import curriculum, nepali  # noqa: F401

__all__ = ["curriculum", "nepali"]
