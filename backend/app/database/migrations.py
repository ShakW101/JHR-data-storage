from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.engine import Engine


MIGRATION_LOCK_ID = 710_2026_0719


class MigrationError(RuntimeError):
    pass


def alembic_config() -> Config:
    backend_root = Path(__file__).resolve().parents[2]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    return config


def current_revision(engine: Engine) -> str | None:
    with engine.connect() as connection:
        try:
            return connection.execute(text("select version_num from alembic_version")).scalar_one_or_none()
        except Exception:
            return None


def expected_revision() -> str | None:
    return alembic_config().get_main_option("script_location") and _script_head(alembic_config())


def run_migrations_with_lock(engine: Engine) -> None:
    with engine.begin() as connection:
        locked = connection.execute(text("select pg_try_advisory_lock(:lock_id)"), {"lock_id": MIGRATION_LOCK_ID}).scalar()
        if not locked:
            raise MigrationError("Another Lepto Research Manager migration is already running.")
    try:
        command.upgrade(alembic_config(), "head")
    finally:
        with engine.begin() as connection:
            connection.execute(text("select pg_advisory_unlock(:lock_id)"), {"lock_id": MIGRATION_LOCK_ID})


def _script_head(config: Config) -> str | None:
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(config)
    return script.get_current_head()
