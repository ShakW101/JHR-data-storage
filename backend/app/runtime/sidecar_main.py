from __future__ import annotations

import logging
import os
from pathlib import Path
import sys

import uvicorn

from app.runtime.secure_store import store_postgres_password


LOGGER = logging.getLogger("lepto.sidecar")


def main() -> None:
    _configure_environment()
    _configure_logging()
    if _handle_runtime_command():
        return
    from app.core.config import get_settings
    from app.database.migrations import run_migrations_with_lock
    from app.database.session import engine

    settings = get_settings()
    if settings.release_mode:
        LOGGER.info("Running database migrations before starting the packaged backend.")
        run_migrations_with_lock(engine)
    uvicorn.run(
        "app.main:app",
        host=settings.backend_host,
        port=settings.backend_port,
        log_level="info",
        access_log=False,
    )


def _handle_runtime_command() -> bool:
    if len(sys.argv) < 2:
        return False
    if sys.argv[1] == "--store-db-password-from-env":
        password = os.environ.get("LEPTO_BOOTSTRAP_POSTGRES_PASSWORD")
        if not password:
            raise RuntimeError("LEPTO_BOOTSTRAP_POSTGRES_PASSWORD is required.")
        path = store_postgres_password(password)
        print(f"Stored packaged database credential at {path}")
        return True
    return False


def _configure_environment() -> None:
    os.environ.setdefault("RELEASE_MODE", "true")
    os.environ.setdefault("BACKEND_HOST", "127.0.0.1")
    os.environ.setdefault("BACKEND_PORT", "18765")
    log_dir = Path(os.environ.get("LOCALAPPDATA", ".")) / "Lepto Research Manager" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("LEPTO_LOG_DIR", str(log_dir))


def _configure_logging() -> None:
    log_dir = Path(os.environ.get("LEPTO_LOG_DIR", "."))
    logging.basicConfig(
        filename=str(log_dir / "lepto-api.log"),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


if __name__ == "__main__":
    main()
