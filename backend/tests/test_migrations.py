"""
The migration chain must run from scratch and match the models.

This file exists because it did not, and nothing caught it. Migration 0001
called ``Base.metadata.create_all()``, which builds whatever the models look
like *today* rather than what they looked like at that revision — so a fresh
database got the final schema, and 0002 then failed trying to rename a column
that had never existed.

A migration is a frozen snapshot. These tests enforce that:

* the chain applies cleanly from nothing to head;
* the resulting schema matches the ORM exactly, so `alembic upgrade` and
  `create_all` cannot silently diverge;
* no migration reads the live models.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

from app.models import Base

BACKEND = Path(__file__).resolve().parent.parent
VERSIONS = BACKEND / "alembic" / "versions"


def _alembic_config(database_url: str):
    from alembic.config import Config
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


@pytest.fixture
def migrated(tmp_path, monkeypatch):
    """Apply every migration to an empty database and hand back its URL."""
    from alembic import command

    import app.core.config as config_module

    database_file = tmp_path / "chain.db"
    url = f"sqlite:///{database_file}"
    # env.py reads settings.DATABASE_URL, so point it at the throwaway file.
    monkeypatch.setattr(type(config_module.settings), "DATABASE_URL",
                        property(lambda self: url), raising=False)

    command.upgrade(_alembic_config(url), "head")
    return url


class TestMigrationChain:
    def test_applies_cleanly_from_nothing(self, migrated):
        """The whole point: 0001 -> head with no manual intervention."""
        inspector = inspect(create_engine(migrated))
        tables = set(inspector.get_table_names())
        assert "alembic_version" in tables
        assert len(tables - {"alembic_version"}) == len(Base.metadata.tables)

    def test_schema_matches_the_orm_exactly(self, migrated):
        """
        Guards against drift in either direction.

        A column added to a model but not to a migration works locally (tests
        use create_all) and breaks in production. A column added to a migration
        but not a model is dead weight nobody notices.
        """
        inspector = inspect(create_engine(migrated))
        problems = []

        db_tables = {t for t in inspector.get_table_names() if t != "alembic_version"}
        orm_tables = set(Base.metadata.tables)
        if db_tables != orm_tables:
            problems.append(
                f"tables differ: only-in-db={db_tables - orm_tables}, "
                f"only-in-orm={orm_tables - db_tables}"
            )

        for table in sorted(db_tables & orm_tables):
            db_columns = {c["name"] for c in inspector.get_columns(table)}
            orm_columns = {c.name for c in Base.metadata.tables[table].columns}
            if db_columns != orm_columns:
                problems.append(
                    f"{table}: only-in-db={db_columns - orm_columns}, "
                    f"only-in-orm={orm_columns - db_columns}"
                )

        assert not problems, "Schema drift:\n  " + "\n  ".join(problems)

    def test_the_publish_rename_actually_happened(self, migrated):
        """0002's rename is only meaningful if 0001 created the old name."""
        columns = {c["name"] for c in inspect(create_engine(migrated)).get_columns("results")}
        assert "is_published" in columns
        assert "published" not in columns

    def test_later_revisions_landed(self, migrated):
        inspector = inspect(create_engine(migrated))
        assert "seat_no" in {c["name"] for c in inspector.get_columns("event_registrations")}
        assert "status_code" in {c["name"] for c in inspector.get_columns("audit_logs")}
        assert "department" in {c["name"] for c in inspector.get_columns("users")}
        assert "login_attempts" in inspector.get_table_names()

    def test_capacity_constraint_survives_migration(self, migrated):
        """The event capacity guarantee is this constraint; losing it is silent."""
        inspector = inspect(create_engine(migrated))
        names = {c["name"] for c in inspector.get_unique_constraints("event_registrations")}
        assert "uq_registration_seat" in names


class TestMigrationHygiene:
    def test_no_migration_reads_the_live_models(self):
        """
        The bug that motivated this file.

        `Base.metadata.create_all()` inside a migration makes the chain
        non-reproducible: it emits today's schema at yesterday's revision.
        """
        # Parsed rather than grepped: 0001's docstring *describes* this mistake,
        # and a text search cannot tell an explanation from an instruction.
        import ast

        offenders = []
        for path in VERSIONS.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Attribute):
                    continue
                if node.attr not in {"create_all", "drop_all"}:
                    continue
                # Match `<anything>.metadata.create_all`.
                owner = node.value
                if isinstance(owner, ast.Attribute) and owner.attr == "metadata":
                    offenders.append(path.name)
                    break
        assert not offenders, (
            f"These migrations read the live models: {offenders}. "
            "Write the DDL out explicitly instead."
        )

    def test_revisions_form_an_unbroken_chain(self):
        revisions, parents = {}, {}
        for path in VERSIONS.glob("*.py"):
            source = path.read_text(encoding="utf-8")
            revision = re.search(r'^revision: str = "([^"]+)"', source, re.M)
            down = re.search(r"^down_revision: [^=]+= (.+)$", source, re.M)
            assert revision, f"{path.name} declares no revision id"
            revisions[revision.group(1)] = path.name
            parents[revision.group(1)] = down.group(1).strip() if down else "None"

        roots = [r for r, p in parents.items() if p == "None"]
        assert len(roots) == 1, f"expected exactly one root revision, found {roots}"

        for revision, parent in parents.items():
            if parent == "None":
                continue
            parent_id = parent.strip('"').strip("'")
            assert parent_id in revisions, (
                f"{revisions[revision]} points at unknown revision {parent_id}"
            )
