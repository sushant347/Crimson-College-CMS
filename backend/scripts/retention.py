#!/usr/bin/env python3
"""
Data retention job.

Intended for a scheduled task — cron on Linux, Task Scheduler on Windows, or a
sidecar container in the Docker stack.

    python scripts/retention.py --dry-run     # report only, delete nothing
    python scripts/retention.py               # apply the default policy
    python scripts/retention.py --audit-days 730

Always run it once with ``--dry-run`` on a new deployment. A job that deletes
data should be observed before it is trusted.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core import retention                       # noqa: E402
from app.database import SessionLocal                # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Purge data past its retention window.")
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would be deleted, delete nothing")
    parser.add_argument("--audit-days", type=int, default=retention.AUDIT_LOG_DAYS)
    parser.add_argument("--attempt-days", type=int, default=retention.LOGIN_ATTEMPT_DAYS)
    parser.add_argument("--token-days", type=int, default=retention.RESET_TOKEN_DAYS)
    args = parser.parse_args()

    mode = "DRY RUN — nothing will be deleted" if args.dry_run else "APPLYING"
    print(f"Data retention · {mode}\n")

    try:
        with SessionLocal() as session:
            results = retention.run_all(
                session,
                dry_run=args.dry_run,
                audit_days=args.audit_days,
                attempt_days=args.attempt_days,
                token_days=args.token_days,
            )
    except Exception as exc:
        print(f"Retention failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    total_removed = 0
    for result in results.values():
        print(f"  {result.summary}")
        total_removed += result.deleted_rows

    if args.dry_run:
        would = sum(r.expired_rows for r in results.values())
        print(f"\nWould remove {would} row(s). Re-run without --dry-run to apply.")
    else:
        print(f"\nRemoved {total_removed} row(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
