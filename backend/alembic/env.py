"""Alembic environment — wires migrations to the app's models and settings."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import settings
from app.database import Base
import app.models  # noqa: F401  — registers every table on Base.metadata

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Emit SQL to stdout without connecting to a database."""
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def compare_server_default(migration_context, inspected_column, metadata_column,
                           inspected_default, metadata_default, rendered_default):
    """MySQL 8 reflects a timestamp expression with an extra pair of parentheses."""
    if migration_context.dialect.name == "mysql":
        clock_defaults = {"now()", "(now())", "current_timestamp", "current_timestamp()"}
        if (inspected_default or "").lower() in clock_defaults and (rendered_default or "").lower() in clock_defaults:
            return False
    # Delegate other defaults, including timestamp precision and ON UPDATE clauses.
    return None


def run_migrations_online() -> None:
    """Run migrations against a live connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=compare_server_default,
            # SQLite cannot ALTER COLUMN, so Alembic emulates it by rebuilding
            # the table. MySQL supports ALTER natively and ignores this, so the
            # production path is unaffected — but it lets the whole chain be
            # exercised against SQLite in tests and CI.
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
