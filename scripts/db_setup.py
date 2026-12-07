#!/usr/bin/env python3
"""
Database bootstrap helper, used by start.bat and start.sh.

Every piece of logic the launchers need that is awkward in shell lives here.

`cmd.exe` mangles nested quotes, so a Python one-liner embedded in a `.bat`
breaks on the first `"` inside a `-c` argument — which is exactly what happened
before this file grew beyond the database helpers. Anything that needs quoting,
regular expressions or a database connection belongs in this script and is
called as a plain subcommand.

    python scripts/db_setup.py --check
    python scripts/db_setup.py --save-password "my password"
    python scripts/db_setup.py --create
    python scripts/db_setup.py --requirements-hash
    python scripts/db_setup.py --ensure-secret
    python scripts/db_setup.py --user-count

Exit code 0 means success, 1 means failure — which is what the launchers test.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / "backend" / ".env"


def read_env() -> dict:
    """Parse backend/.env into a dict, tolerating quotes and blank lines."""
    values: dict[str, str] = {}
    if not ENV_FILE.exists():
        return values
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def write_env_value(key: str, value: str) -> None:
    """Replace one key in .env, leaving comments and ordering intact."""
    text = ENV_FILE.read_text(encoding="utf-8")
    pattern = rf"^{re.escape(key)}=.*$"
    if re.search(pattern, text, flags=re.M):
        text = re.sub(pattern, f"{key}={value}", text, flags=re.M)
    else:
        text = text.rstrip("\n") + f"\n{key}={value}\n"
    ENV_FILE.write_text(text, encoding="utf-8")


def connect(host: str, port: int, user: str, password: str, database: str | None = None):
    import pymysql
    return pymysql.connect(
        host=host, port=port, user=user, password=password,
        database=database, connect_timeout=5,
    )


def check(env: dict) -> int:
    """Can we reach MySQL with the credentials currently in .env?"""
    try:
        connect(
            env.get("DB_HOST", "localhost"), int(env.get("DB_PORT", 3306)),
            env.get("DB_USER", "root"), env.get("DB_PASSWORD", ""),
        ).close()
        return 0
    except Exception:
        return 1


def save_password(env: dict, password: str) -> int:
    """Verify a candidate password, and persist it only if it works."""
    try:
        connect(
            env.get("DB_HOST", "localhost"), int(env.get("DB_PORT", 3306)),
            env.get("DB_USER", "root"), password,
        ).close()
    except Exception as exc:
        print(f"    Could not connect: {exc}", file=sys.stderr)
        return 1
    write_env_value("DB_PASSWORD", password)
    print("    + Password saved to backend/.env")
    return 0


def create(env: dict) -> int:
    """Create the database if it does not exist. Safe to run repeatedly."""
    name = env.get("DB_NAME", "campus_hub_db")
    try:
        connection = connect(
            env.get("DB_HOST", "localhost"), int(env.get("DB_PORT", 3306)),
            env.get("DB_USER", "root"), env.get("DB_PASSWORD", ""),
        )
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
        connection.commit()
        connection.close()
        print(f"    + Database '{name}' is ready")
        return 0
    except Exception as exc:
        print(f"    Could not create the database: {exc}", file=sys.stderr)
        return 1


def drop_database(env: dict) -> int:
    """
    Drop the database entirely, so the migration chain can run from scratch.

    Destructive and deliberately explicit — the launchers only call this behind
    a `--fresh` flag. Needed when a database was built by a broken migration and
    is now at a revision that does not match its actual schema; no amount of
    `upgrade` can fix that, because Alembic believes it has already run.
    """
    name = env.get("DB_NAME", "campus_hub_db")
    try:
        connection = connect(
            env.get("DB_HOST", "localhost"), int(env.get("DB_PORT", 3306)),
            env.get("DB_USER", "root"), env.get("DB_PASSWORD", ""),
        )
        with connection.cursor() as cursor:
            cursor.execute(f"DROP DATABASE IF EXISTS `{name}`")
        connection.commit()
        connection.close()
        print(f"    + Dropped database '{name}'")
        return 0
    except Exception as exc:
        print(f"    Could not drop the database: {exc}", file=sys.stderr)
        return 1


def requirements_hash() -> int:
    """
    Print a short hash of the runtime and development requirement files.

    The launchers use it to name a stamp file, so packages are reinstalled when
    the requirements actually change and skipped otherwise.
    """
    import hashlib
    paths = [
        PROJECT_ROOT / "backend" / "requirements.txt",
        PROJECT_ROOT / "backend" / "requirements-dev.txt",
    ]
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    print(digest.hexdigest()[:16])
    return 0


def ensure_secret() -> int:
    """
    Replace a placeholder SECRET_KEY with a real one.

    Without this the app still runs in development — it generates an ephemeral
    key per process — but every restart invalidates existing logins, which is
    confusing the first time it happens.
    """
    import secrets

    if not ENV_FILE.exists():
        print("    backend/.env is missing", file=sys.stderr)
        return 1

    text = ENV_FILE.read_text(encoding="utf-8")
    match = re.search(r"^SECRET_KEY=(.*)$", text, flags=re.M)
    current = match.group(1).strip().strip('"').strip("'") if match else ""

    if current and not current.startswith("CHANGE_ME"):
        print("    + SECRET_KEY already set")
        return 0

    write_env_value("SECRET_KEY", f'"{secrets.token_urlsafe(64)}"')
    print("    + Generated a real SECRET_KEY")
    return 0


def docker_env() -> int:
    """
    Write a Docker .env with freshly generated secrets.

    Compose refuses to start without these, deliberately — a stack that boots
    with a default password is worse than one that will not boot at all.
    """
    import secrets

    template = PROJECT_ROOT / ".env.docker.example"
    target = PROJECT_ROOT / ".env"
    if target.exists():
        print("    + .env already exists")
        return 0

    text = template.read_text(encoding="utf-8")
    for key, value in (
        ("DB_PASSWORD", secrets.token_urlsafe(24)),
        ("DB_ROOT_PASSWORD", secrets.token_urlsafe(24)),
        ("SECRET_KEY", secrets.token_urlsafe(64)),
    ):
        text = re.sub(rf"^{key}=.*$", f"{key}={value}", text, flags=re.M)
    target.write_text(text, encoding="utf-8")
    print("    + Generated .env with random secrets")
    return 0


def user_count() -> int:
    """
    Print how many user accounts exist, so the launcher knows whether to seed.

    Prints 0 on any failure — an unreadable database is indistinguishable from
    an empty one for this purpose, and seeding is safe either way.
    """
    backend = PROJECT_ROOT / "backend"
    sys.path.insert(0, str(backend))
    try:
        from sqlalchemy import func, select

        from app.database import SessionLocal
        from app.models import User

        with SessionLocal() as session:
            print(int(session.execute(select(func.count(User.user_id))).scalar_one() or 0))
    except Exception:
        print(0)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Database bootstrap helper.")
    parser.add_argument("--check", action="store_true",
                        help="test the connection using backend/.env")
    parser.add_argument("--save-password", metavar="PASSWORD",
                        help="verify a password and write it to backend/.env")
    parser.add_argument("--create", action="store_true",
                        help="create the database if it is missing")
    parser.add_argument("--requirements-hash", action="store_true",
                        help="print a short hash of requirements.txt")
    parser.add_argument("--ensure-secret", action="store_true",
                        help="replace a placeholder SECRET_KEY with a real one")
    parser.add_argument("--user-count", action="store_true",
                        help="print the number of user accounts (0 if unreadable)")
    parser.add_argument("--docker-env", action="store_true",
                        help="write a Docker .env with generated secrets")
    parser.add_argument("--drop", action="store_true",
                        help="DESTRUCTIVE: drop the database so it can be rebuilt")
    args = parser.parse_args()

    # These three need no database connection.
    if args.requirements_hash:
        return requirements_hash()
    if args.ensure_secret:
        return ensure_secret()
    if args.user_count:
        return user_count()
    if args.docker_env:
        return docker_env()

    env = read_env()
    if args.check:
        return check(env)
    if args.save_password is not None:
        return save_password(env, args.save_password)
    if args.create:
        return create(env)
    if args.drop:
        return drop_database(env)

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
