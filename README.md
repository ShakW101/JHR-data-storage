# Lepto Research Manager

A metadata-driven desktop research record manager for leptospirosis case records. The initial dataset is `data/cleaned_JHR_asterisk_columns_only.csv`, but the application is intentionally not built around hardcoded fields such as Age, Sex, Country, Fever, or Death. Fields, options, validation rules, grouping, display order, and table behavior live in database metadata.

## CSV Inference Summary

The supplied CSV has 79 rows and 31 columns. Headers end in `*`; the seed importer removes that marker for display names and stable field keys while preserving the original source column.

Important inferred decisions:

- `Year*` is Text, not Number, because values include `2014/16`, `2012/2006`, and `2006/2010`.
- `Country*` is Text in the simplified model.
- `Age*` is Number with configurable seed constraints `0..130`.
- `hospital_stay_days_cleaned*` is Number because values include decimal day conversions.
- `antibiotic_other*` is Text because cells include free-text combinations such as `Levo,MiNocycline`, `Genta/Flagy`, and `Sal/AZ/Met`.
- Binned fields are imported as ordinary categorical fields and are not recomputed in v1.
- Patient fields are grouped under `Patient Demographics`; antibiotic fields under `Antibiotics Given`; steroid fields under `Steroids Given`.
- All `tod_` fields are grouped under `Type of Deterioration`; the internal key keeps the `tod_` prefix and the display name removes it.
- `NM`, `No`, `None`, and blank values are distinct. Blank means no value; `NM`, `No`, and `None` remain literal category values when configured.

## Architecture

The backend uses a typed EAV model:

- `records` stores stable record metadata and managed PDF metadata.
- `field_types`, `field_groups`, `field_definitions`, and `field_options` describe the data model.
- The application exposes only five field types: Text, Number, Date, Category, and True/False.
- `record_values` stores typed values in text, numeric, date, boolean, and single-category option columns.
- `record_change_log` records record, value, and managed PDF changes.

The React UI fetches metadata and dynamically renders forms, tables, details, and field-management screens. The backend independently validates every submitted value using database metadata.

Every field group, field definition, and category option now has a required `Description`. These descriptions are intended to capture the research meaning and context needed for future AI-assisted document extraction. The application does not perform AI extraction yet, and no data is sent to external AI services.

## Technology

- Desktop: Tauri 2, Rust command for choosing the managed PDF storage folder
- Frontend: React, TypeScript, Vite, Material UI, TanStack Query, TanStack Table-ready structure, React Hook Form, Zod-ready structure
- Backend: Python 3.12 target, FastAPI, SQLAlchemy 2, Pydantic 2, Alembic, pandas, keyring, OpenAI Python SDK
- Database: PostgreSQL via Docker Compose
- Tests: Pytest, Vitest, React Testing Library

## Windows Desktop Release

The initial Windows release foundation targets application version `1.0.0`, draft GitHub Releases, a Tauri 2 NSIS installer, and a PyInstaller-packaged FastAPI sidecar. PostgreSQL is installed and managed separately.

Development mode is unchanged: Docker PostgreSQL and the local FastAPI server still run separately. Packaged release mode uses backend port `18765` and reads `DATABASE_URL` for PostgreSQL. If `DATABASE_URL` is not set, it uses `postgresql+psycopg://postgres:postgres@localhost:5432/jhr_records`.

See [WINDOWS_RELEASE.md](WINDOWS_RELEASE.md) for build scripts, updater signing-key steps, manual PostgreSQL setup, clean-VM validation, and current limitations.

## Windows Setup

Install:

1. Git for Windows.
2. Node.js LTS.
3. Python 3.12.
4. Rust toolchain with `rustup`.
5. Microsoft C++ Build Tools for Tauri.
6. Docker Desktop.

Then:

```powershell
copy .env.example .env
docker compose up -d

cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]
alembic upgrade head
$env:PYTHONPATH='.'
python scripts\seed.py --csv ..\data\cleaned_JHR_asterisk_columns_only.csv
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If the seed script cannot import `app` before the editable install is complete, run it with:

```powershell
$env:PYTHONPATH='.'
python scripts\seed.py --csv ..\data\cleaned_JHR_asterisk_columns_only.csv
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

For Tauri development:

```powershell
npm install
npm --prefix frontend install
npm --prefix frontend run build
cd src-tauri
cargo tauri dev
```

Version 1 expects PostgreSQL and FastAPI to run separately. The Tauri app is structured so a future packaged version can start a bundled backend process, but PostgreSQL is not embedded.

## Seed Commands

Dry run:

```powershell
cd backend
python scripts\seed.py --csv ..\data\cleaned_JHR_asterisk_columns_only.csv --dry-run
```

Commit seed:

```powershell
cd backend
python scripts\seed.py --csv ..\data\cleaned_JHR_asterisk_columns_only.csv
```

The seed is idempotent: it creates generic field types, groups, definitions, options, and records only when missing.

## Running Tests

```powershell
cd backend
pytest

cd ..\frontend
npm test
```

## OpenAI API Key Configuration

OpenAI API-key support is limited to secure configuration, replacement, removal, and an explicit authentication test. The application does not send PDFs, record data, metadata descriptions, or patient information to OpenAI in this stage.

Use Settings > OpenAI API to save a key. The full key is stored in Windows Credential Manager using service `JHRRecordManager.OpenAI` and account `openai_api_key`. PostgreSQL stores only safe metadata such as configured status, credential reference, last four characters, timestamps, and sanitized test results.

The Test connection action uses the backend to retrieve the key and call OpenAI's model-list endpoint to verify authentication. A successful test does not prove available balance, access to every model, or readiness for PDF extraction.

See [OPENAI_CONFIGURATION.md](OPENAI_CONFIGURATION.md) for details.

## AI Extraction Prompt

The Records page includes `Copy AI Prompt`, which asks the backend to generate the canonical metadata-driven extraction prompt and copies the exact returned text to the clipboard. The frontend does not build the prompt.

Prompt generation has three parts: a hardcoded introduction and extraction rules, a dynamic metadata section from active groups/fields/category options, and a dynamic JSON template from active field keys. The prompt is cached in backend process memory and invalidated when prompt-relevant metadata changes.

The prompt preview itself does not send PDFs or records to OpenAI. See [AI_EXTRACTION_PROMPT.md](AI_EXTRACTION_PROMPT.md).

## AI PDF Extraction

The Create Record page includes an optional `Extract Data with AI` action after a PDF is selected. The selected PDF stays temporary in the browser/Tauri page state until the user explicitly clicks extraction. The backend then retrieves the secure OpenAI key, reuses the canonical prompt, builds a strict metadata-driven JSON Schema, uploads the PDF with `purpose="user_data"`, calls the Responses API with `gpt-5.4`, medium reasoning, and `store=false`, validates the structured result, and deletes the temporary OpenAI file.

The AI response supports zero, one, or multiple patient cases through a `number_of_cases` and `cases` wrapper. Zero cases show a no-cases dialog and populate nothing. One case behaves like the original flow. Multiple cases are reviewed one at a time with `Save and Next` and `Discard and Next` on non-final cases, while the final case uses the normal Save button.

Valid suggestions are inserted into the unsaved form for human review. Existing manually edited values are preserved by default for one-case extraction, and records are not saved automatically. The selected PDF is stored in the managed PDF directory only after each reviewed case is saved successfully.

See [AI_PDF_EXTRACTION.md](AI_PDF_EXTRACTION.md) for privacy, validation, audit, and smoke-test details.

## AI Custom Extraction Instructions

Settings includes an `AI Extraction Custom Instructions` editor for researcher-defined guidance that applies across fields. Saved instructions are inserted near the end of the canonical extraction prompt after the metadata and required JSON structure, immediately before the final JSON-only command.

Blank or whitespace-only instructions disable the feature and omit the entire custom section. Custom instructions can guide extraction and interpretation, but they cannot change field keys, field types, allowed category values, the strict JSON Schema, or backend validation.

See [AI_CUSTOM_EXTRACTION_INSTRUCTIONS.md](AI_CUSTOM_EXTRACTION_INSTRUCTIONS.md).

## Deleted Records

The main Records table shows active records only. The old `Show Deleted` checkbox has been replaced by a `Deleted Records` toolbar button that opens a dedicated modal dialog for soft-deleted records.

Deleted records can be searched, paginated, viewed in a condensed read-only detail layout, restored, or permanently deleted from that dialog. Deleted records must be restored before editing or changing PDFs. Existing managed PDFs can still be opened while a record is deleted, but upload, replace, remove, and AI extraction controls are hidden.

Deleted records are retained for 30 days from `deleted_at`. Cleanup runs at backend startup, before loading the Deleted Records list, and periodically while the backend is active. Manual permanent deletion and Delete All require confirmation and reuse the same backend permanent-deletion service as automatic retention cleanup.

See [DELETED_RECORDS.md](DELETED_RECORDS.md).

## Records Master-Detail Layout

Opening or editing an active record from the Records page now keeps the user in the Records workspace. The page switches from the normal full-width table into a split layout with a condensed active-record table on the left and the selected record view or edit panel on the right.

The Records page uses metadata-driven filters instead of a single global search bar. Add Filters lets the user select any active non-date metadata field, then enter a text contains filter, inclusive Number range, Category checkbox selections, or a True/False value. Filters are applied server-side, combined with AND across fields, and Category selections are OR within that field.

In split mode, the left table shows only Identifier, Year, Age, and Sex. The entire row opens the record, including keyboard activation with Enter or Space. View, Edit, Delete, PDF, AI actions, and filter controls are hidden from the condensed rows; those actions remain available from the right-side record panel where appropriate. Active filters stay applied while hidden. The normal Records toolbar actions and filter controls return when the user clicks Back to Records from View mode.

Edit mode runs inside the right panel with explicit Save and Cancel actions. Dirty edits are protected when cancelling or switching to another record.

See [RECORDS_MASTER_DETAIL_LAYOUT.md](RECORDS_MASTER_DETAIL_LAYOUT.md).

## Adding Fields

Use the Fields screen to create a new metadata row. Choose one of the five user-facing field types: Text, Number, Date, Category, or True/False.

Each field requires a Description explaining what the value represents and how it should be interpreted. This is separate from placeholder text, numeric unit, category values, and validation rules.

For Category fields, the creation dialog shows a category-options editor. Add one or more option rows with stable internal values, display labels, and option-specific descriptions before saving. The backend creates the field and initial options in one transaction; if any option is blank, undescribed, or duplicated, the field is not partially created. Category currently stores one selected value per record.

Number stores both whole numbers and decimal values in PostgreSQL `NUMERIC`. Decimal places and whole-number preference are validation/display settings, not separate field types.

Direct SQL metadata edits are also supported. After inserting valid metadata rows, use the Refresh Metadata button in the UI. Direct inserts must satisfy database constraints, including non-empty descriptions, and should not change field type for fields with existing values.

## Field Groups

Groups are metadata rows in PostgreSQL, not frontend constants. The initial groups are ordered:

1. Patient Demographics
2. General
3. Antibiotics Given
4. Steroids Given
5. Type of Deterioration

Use the Groups screen to add, edit, activate/deactivate, reorder, or delete groups. Reordering writes numeric `display_order` values and immediately refreshes forms and record details. New and edited fields select from active groups; existing fields assigned to inactive groups remain readable.

Group descriptions are required. They should describe the broader research context shared by fields in the group, not merely repeat the group name.

Permanent group deletion requires typing the group display name exactly and is allowed only when no fields reference the group. Move fields to another group first, or deactivate the group if historical organization should be preserved.

The migration corrected supported system metadata from the old steroid typo form to `steroid_*` if it existed. This database already used the corrected steroid keys. It also found `antibiotic_meropenem` as the actual field key and preserved that stable key while displaying it as `Meropenem`.

## Categories

Category values must exist in `field_options`. The backend rejects unconfigured or inactive options for new submissions. Historical records can still display inactive options. Referenced options should be deactivated, not deleted.

Options can be added later from the field-management dialog. You can edit display labels, display order, and active state. `option_value` is treated as the stable internal identifier. Permanent option deletion requires typing the option display label exactly and is allowed only when the option usage count is zero. If an option is used by records, deletion is rejected and deactivation is recommended.

Option descriptions are required and scoped to the owning field. Repeated option values such as `Yes`, `No`, and `NM` can have different meanings depending on the field, so their descriptions are stored per field option rather than globally.

## Description Completeness

The backend exposes `/api/metadata/description-status` to report whether active groups, fields, and category options have non-placeholder descriptions. Metadata marked with `TODO:` is valid for storage but is flagged as requiring review. The Fields and Groups screens show warnings and a “Show metadata needing descriptions” filter.

The current migration populated descriptions for existing metadata and flagged one uncertain category option for review: `tod_tachycardia:yo`. Until that placeholder is replaced with a meaningful reviewed description, metadata should not be considered ready for future AI extraction.

## Field Deactivation And Deletion

Deactivation is reversible: it hides the field from normal active workflows while preserving metadata and historical record values.

Permanent field deletion is destructive and appears in the field dialog danger zone. It requires typing the field display name exactly. The backend independently checks usage at deletion time and rejects deletion when any record values use the field. Unused categorical fields delete their unused options in the same transaction.

## Metadata Auditing

Metadata changes are written to `metadata_change_log`, including field-group creation, update, activation, deactivation, reordering, deletion, field movement between groups, field creation, update, activation, deactivation, deletion, category creation, update, activation, deactivation, reordering, and deletion. Deletion audit rows preserve identifying snapshots such as group key, field key, display name, option values, usage counts, and confirmation method.

Description creation and changes are audited with metadata actions such as `group_description_created`, `field_description_created`, `category_description_created`, and their corresponding changed actions.

Field-type simplification is also audited with `field_type_migrated` rows. Generate the migration report with:

```powershell
cd backend
$env:PYTHONPATH='.'
python scripts\field_type_migration_report.py
```

## Managed PDF Storage

Record PDFs are stored as managed copies in a configured backend-local storage directory. The record PDF chooser uses the same HTML file input in Chrome and Tauri, so the app receives file contents and the original filename without depending on the source path. Chrome intentionally hides the original local path.

The default storage location is `D:\Lepto Research PDFs`. Stored files are renamed from the record identifier, such as `JHR-0001.pdf`. The original source PDF is not renamed, moved, edited, or deleted.

See [PDF_STORAGE.md](PDF_STORAGE.md) for storage settings, validation, replacement, removal, missing-file handling, and security details.

## Backups

For Docker PostgreSQL:

```powershell
docker exec jhr-records-postgres pg_dump -U postgres jhr_records > jhr_records_backup.sql
```

Also back up the configured managed PDF storage directory.

## Known Limitations

- The interactive future CSV mapping wizard is scaffolded but not fully implemented; the initial seed importer and CSV export are implemented.
- Record filters currently support Text, Number, Category, and True/False fields. Date fields are intentionally excluded until a date-range UI is added.
- Tauri compilation currently requires adding the Windows icon asset referenced by Tauri's build step at `src-tauri/icons/icon.ico`.
