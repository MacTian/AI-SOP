"""Alembic environment for AI SOP Monitor."""

from logging.config import fileConfig
from pathlib import Path
import sys

from alembic import context
from sqlalchemy import engine_from_config, pool

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import settings  # noqa: E402
from backend.models.database import Base  # noqa: E402
import backend.models.alert  # noqa: E402,F401
import backend.models.audit  # noqa: E402,F401
import backend.models.bridge_consumer  # noqa: E402,F401
import backend.models.integration_ack  # noqa: E402,F401
import backend.models.media_ticket  # noqa: E402,F401
import backend.models.outbox  # noqa: E402,F401
import backend.models.record  # noqa: E402,F401
import backend.models.sop_run  # noqa: E402,F401
import backend.models.user  # noqa: E402,F401

config = context.config
# Alembic's ConfigParser treats % specially; escape it for URL passwords.
config.set_main_option(
    "sqlalchemy.url", settings.database_url.replace("%", "%%")
)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
