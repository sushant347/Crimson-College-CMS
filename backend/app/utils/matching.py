"""
Lost & Found matching heuristic.

Kept out of the router so it can be unit-tested on its own and reused by a
future notification job.

The rule
--------
A candidate matches a reported item when **all** of the following hold:

1. **Opposite type.** A "Lost" report is matched against "Found" listings and
   vice versa. Matching like against like would only ever surface duplicates.
2. **Same category.** Categories are a coarse but reliable discriminator; a
   found calculator is never a lost umbrella.
3. **Still open.** An item already claimed or returned cannot be the answer.
4. **Within ±14 days.** An item found long before it was lost is not the same
   item, and the trail goes cold after a fortnight. The window is applied in
   *both* directions because reports arrive out of order — people often report a
   loss days after the item was already handed in.

Candidates are then scored so the most plausible appear first. Scoring is a
deliberate tie-breaker, not a claim of certainty: the endpoint returns
*suggestions* for a human to judge, and every match is confirmed in person.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import List, Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import ItemStatus, ItemType, LostFoundItem

# How many days either side of the report still counts as plausible.
MATCH_WINDOW_DAYS = 14
# Cap on returned suggestions — beyond this the list stops being useful.
MAX_SUGGESTIONS = 10

# Words too common to carry signal when comparing free-text descriptions.
_STOPWORDS = frozenset({
    "the", "a", "an", "and", "or", "of", "in", "on", "at", "to", "for", "with",
    "my", "is", "was", "it", "this", "that", "near", "from", "have", "has",
    "lost", "found", "item", "items", "please", "someone", "somewhere",
})


def _tokens(*parts: str | None) -> set[str]:
    """Lower-cased significant words drawn from the supplied text fields."""
    text = " ".join(part for part in parts if part)
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {word for word in words if len(word) > 2 and word not in _STOPWORDS}


def score_match(item: LostFoundItem, candidate: LostFoundItem) -> float:
    """
    Plausibility score in 0–100 for one candidate against one item.

    Weighting reflects how much each signal is actually worth:

    * **50** — shared words in the title and description. The strongest signal
      available: "black casio calculator" against "casio calculator black" is
      almost certainly the same object.
    * **30** — proximity in time. Same-day is far more likely than 13 days apart,
      so this decays linearly across the window.
    * **20** — same reported location.
    """
    score = 0.0

    # ── Text overlap (Jaccard over significant words) ────────────────────────
    item_words = _tokens(item.title, item.description)
    candidate_words = _tokens(candidate.title, candidate.description)
    if item_words and candidate_words:
        shared = item_words & candidate_words
        union = item_words | candidate_words
        score += 50.0 * (len(shared) / len(union))

    # ── Date proximity, decaying across the window ───────────────────────────
    gap = abs((candidate.reported_date - item.reported_date).days)
    score += 30.0 * max(0.0, 1.0 - (gap / MATCH_WINDOW_DAYS))

    # ── Location ─────────────────────────────────────────────────────────────
    if item.location and candidate.location:
        if item.location.strip().lower() == candidate.location.strip().lower():
            score += 20.0
        elif _tokens(item.location) & _tokens(candidate.location):
            score += 10.0

    return round(min(score, 100.0), 1)


def find_potential_matches(
    db: Session,
    item: LostFoundItem,
    *,
    window_days: int = MATCH_WINDOW_DAYS,
    limit: int = MAX_SUGGESTIONS,
) -> List[LostFoundItem]:
    """
    Return open listings of the opposite type that could be `item`.

    The type, category, status and date-window filters are all pushed into the
    SQL ``WHERE`` clause, so the database returns only plausible rows; scoring
    then runs over that small set in Python. The composite index
    ``(category, reported_date)`` on the model serves this query.

    Ordered by descending score, so the most likely candidate is first.
    """
    opposite = ItemType.FOUND if item.type == ItemType.LOST else ItemType.LOST
    window_start = item.reported_date - timedelta(days=window_days)
    window_end = item.reported_date + timedelta(days=window_days)

    stmt = (
        select(LostFoundItem)
        .options(selectinload(LostFoundItem.reporter))
        .where(
            LostFoundItem.item_id != item.item_id,
            LostFoundItem.type == opposite,
            LostFoundItem.status == ItemStatus.OPEN,
            LostFoundItem.reported_date >= window_start,
            LostFoundItem.reported_date <= window_end,
        )
    )
    # Category is the primary discriminator, but an uncategorised report should
    # still be matched rather than silently returning nothing.
    if item.category:
        stmt = stmt.where(LostFoundItem.category == item.category)

    candidates: Sequence[LostFoundItem] = db.execute(
        stmt.order_by(LostFoundItem.reported_date.desc())
    ).scalars().all()

    ranked = sorted(candidates, key=lambda other: score_match(item, other), reverse=True)
    return list(ranked[:limit])


def annotate_scores(
    item: LostFoundItem, candidates: Sequence[LostFoundItem]
) -> List[tuple[LostFoundItem, float]]:
    """Pair each candidate with its score, for responses that surface it."""
    return [(candidate, score_match(item, candidate)) for candidate in candidates]
