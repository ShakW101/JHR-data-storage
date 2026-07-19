from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import ai, import_export, metadata, records, settings as settings_api, system
from app.core.config import get_settings
from app.core.version import APP_VERSION, BACKEND_NAME
from app.services.csv_backup_service import run_csv_backup_if_due_on_startup, start_csv_backup_worker
from app.services.deleted_record_service import purge_expired_records_on_startup, start_deleted_record_retention_worker


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=BACKEND_NAME, version=APP_VERSION)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(metadata.router)
    app.include_router(records.router)
    app.include_router(import_export.router)
    app.include_router(settings_api.router)
    app.include_router(ai.router)
    app.include_router(system.router)

    @app.on_event("startup")
    def run_startup_maintenance() -> None:
        purge_expired_records_on_startup()
        start_deleted_record_retention_worker()
        run_csv_backup_if_due_on_startup()
        start_csv_backup_worker()

    return app


app = create_app()
