import argparse
import json
from pathlib import Path

from app.database.session import SessionLocal
from app.import_export.seed import seed_from_csv


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed metadata and records from the cleaned JHR CSV.")
    parser.add_argument(
        "--csv",
        type=Path,
        default=Path("../data/cleaned_JHR_asterisk_columns_only.csv"),
        help="Path to the source CSV.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Inspect and validate without committing.")
    args = parser.parse_args()

    with SessionLocal() as db:
        summary = seed_from_csv(db, args.csv.resolve(), dry_run=args.dry_run)
        print(json.dumps(summary.__dict__, indent=2, default=str))


if __name__ == "__main__":
    main()
