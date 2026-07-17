from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile

from app.ai.record_extraction_service import record_extraction_service
from app.database.session import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser(description="Manually smoke-test OpenAI PDF extraction without saving a record.")
    parser.add_argument("pdf_path", type=Path)
    args = parser.parse_args()
    path = args.pdf_path.resolve()
    if not path.is_file():
        raise SystemExit(f"PDF not found: {path}")
    print("This will send the selected PDF to OpenAI for a one-off extraction smoke test.")
    print("No record will be created, and extracted values will not be saved.")
    confirmation = input('Type "SEND PDF TO OPENAI" to continue: ')
    if confirmation != "SEND PDF TO OPENAI":
        raise SystemExit("Cancelled.")

    async def run() -> None:
        db = SessionLocal()
        try:
            upload = UploadFile(
                file=BytesIO(path.read_bytes()),
                filename=path.name,
                headers={"content-type": "application/pdf"},
            )
            result = await record_extraction_service.extract(db, pdf=upload, client_extraction_id="manual-smoke-test")
            populated = sum(value is not None for case in result.cases for value in case.values())
            print(f"Status: {result.status}")
            print(f"Cases: {result.number_of_cases}")
            print(f"Model: {result.model}")
            print(f"Metadata revision: {result.metadata_revision}")
            print(f"Prompt SHA-256: {result.prompt_sha256}")
            print(f"Populated fields: {populated}")
            print(f"Warnings: {len(result.warnings)}")
            if result.usage:
                print(f"Usage: {result.usage.model_dump(exclude_none=True)}")
        finally:
            db.close()

    import anyio

    anyio.run(run)


if __name__ == "__main__":
    main()
