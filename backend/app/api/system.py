from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from app.core.config import get_settings
from app.core.version import APP_NAME, APP_VERSION, BACKEND_NAME
from app.database.migrations import current_revision, expected_revision
from app.database.session import engine

router = APIRouter(tags=["system"])


@router.get("/health")
def health():
    database_reachable = False
    migration_current = None
    migration_expected = expected_revision()
    try:
        with engine.connect() as connection:
            connection.execute(text("select 1"))
        database_reachable = True
        migration_current = current_revision(engine)
    except Exception:
        database_reachable = False

    migrations_ok = bool(database_reachable and migration_current == migration_expected)
    return {
        "status": "ok" if database_reachable and migrations_ok else "starting",
        "backend": "running",
        "database": "reachable" if database_reachable else "unreachable",
        "migrations": {
            "current": migration_current,
            "expected": migration_expected,
            "ok": migrations_ok,
        },
        "version": APP_VERSION,
    }


@router.get("/version")
def version():
    settings = get_settings()
    return {
        "application": APP_NAME,
        "backend": BACKEND_NAME,
        "version": APP_VERSION,
        "release_mode": settings.release_mode,
    }
