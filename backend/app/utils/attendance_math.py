"""
Attendance headroom.

A percentage tells a student where they stand; it does not tell them what to do.
"You are at 78%" leaves them to work out for themselves whether skipping
tomorrow's lecture costs them their exam eligibility. These two functions answer
the question they actually have.

Both are pure arithmetic over integers, so they are exact — no floating-point
comparison decides whether someone sits an examination.
"""

from __future__ import annotations

from math import ceil, floor


def classes_can_miss(attended: int, held: int, threshold: int) -> int:
    """
    How many further classes may be missed while staying at or above threshold.

    Starting from ``attended`` of ``held``, missing ``m`` more gives::

        attended / (held + m)  >=  threshold / 100

    Rearranged for the largest integer ``m`` that still satisfies it::

        m  <=  (attended * 100 / threshold) - held

    Returns 0 when the student is already at or below the line — never a
    negative number, because "you may miss -2 classes" is not an answer.

    A student with no classes held yet has full headroom in principle, but the
    honest answer is 0: there is nothing to be safe about.
    """
    if held <= 0 or attended <= 0 or threshold <= 0:
        return 0
    if threshold >= 100:
        return 0

    # floor() of an exact rational: compute with integers to avoid a float
    # rounding error deciding someone's eligibility.
    allowed_total = (attended * 100) // threshold
    return max(floor(allowed_total - held), 0)


def classes_must_attend(attended: int, held: int, threshold: int) -> int:
    """
    How many consecutive classes must be attended to climb back to threshold.

    Attending the next ``n`` without missing any gives::

        (attended + n) / (held + n)  >=  threshold / 100

    Rearranged::

        n  >=  (threshold * held - 100 * attended) / (100 - threshold)

    Returns 0 when the student is already at or above the line.

    At a threshold of 100 the requirement is unreachable once a single class has
    been missed — the formula divides by zero — so that case returns 0 rather
    than raising. It is a configuration nobody should use, but it should not
    crash a dashboard.
    """
    if held <= 0 or threshold <= 0 or threshold >= 100:
        return 0
    if attended * 100 >= threshold * held:
        return 0

    numerator = threshold * held - 100 * attended
    denominator = 100 - threshold
    return max(ceil(numerator / denominator), 0)


def eligibility_note(attended: int, held: int, threshold: int) -> str:
    """
    One plain sentence a student can act on.

    Deliberately concrete: a number of classes, not a percentage. "You can miss
    3 more" is something a person can hold in their head walking to a lecture.
    """
    if held <= 0:
        return "No classes recorded yet."

    percentage = attended / held * 100
    if percentage >= threshold:
        spare = classes_can_miss(attended, held, threshold)
        if spare == 0:
            return f"At the {threshold}% line — missing even one more class drops you below it."
        if spare == 1:
            return "You can miss 1 more class and stay eligible."
        return f"You can miss {spare} more classes and stay eligible."

    needed = classes_must_attend(attended, held, threshold)
    if needed == 1:
        return "Attend the next class to return above the line."
    return f"Attend the next {needed} classes without missing any to return above the line."
