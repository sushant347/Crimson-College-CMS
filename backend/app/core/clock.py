"""
The application's clock.

Every timestamp in the system comes from here. That is the whole point: the
codebase previously mixed three different notions of "now", and they disagreed.

* ``server_default=func.now()`` asked the **database**, which runs UTC in a
  container.
* ``datetime.now()`` asked the **application process**, which runs local time.
* ``datetime.now(timezone.utc)`` produced a **timezone-aware UTC** value that
  was then written into a naive column.

With a +05:45 offset the three were nearly six hours apart. The consequences
were not theoretical: login throttling never triggered because every attempt
looked older than the window; a complaint's ``resolved_at`` sorted *before* its
``created_at`` in the audit history; and turnaround averages were computed
across a six-hour phantom gap.

The rule
--------
One function, one clock, naive local time — matching the naive ``DATETIME``
columns the schema declares. Anything that needs a timestamp calls ``now()``.

The one exception is JWT ``iat``/``exp``: RFC 7519 defines those as UNIX epoch
seconds, which are UTC by definition, so ``core/security.py`` uses an explicit
UTC-aware value there and says so.
Nothing calls ``datetime.now()``, ``datetime.utcnow()`` or
``datetime.now(timezone.utc)`` directly.

Why naive local rather than UTC
-------------------------------
The columns are naive ``DATETIME`` and every existing comparison in the codebase
is against naive local time. Storing UTC would be the better choice in a
system serving multiple timezones; this one serves a single campus, and
consistency is worth far more here than notional correctness. The decision is
recorded in one place so it can be revisited by changing one function.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta


def now() -> datetime:
    """
    Current time as a naive ``datetime``, matching the schema's columns.

    Naive on purpose: writing an aware datetime into a naive column silently
    discards the offset, which is how the original bug arose.
    """
    return datetime.now()


def today() -> date:
    """Current date on the same clock as `now()`."""
    return now().date()


def minutes_ago(minutes: int) -> datetime:
    return now() - timedelta(minutes=minutes)


def days_ago(days: int) -> datetime:
    return now() - timedelta(days=days)


def hours_between(start: datetime, end: datetime) -> float:
    """
    Whole hours between two timestamps, tolerant of a stray aware value.

    Defensive rather than trusting: a single aware datetime reaching this
    function would otherwise raise `TypeError` deep inside a report.
    """
    if start.tzinfo is not None:
        start = start.replace(tzinfo=None)
    if end.tzinfo is not None:
        end = end.replace(tzinfo=None)
    return round((end - start).total_seconds() / 3600, 2)
