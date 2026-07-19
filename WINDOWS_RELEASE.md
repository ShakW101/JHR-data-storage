# Windows Desktop Release System

This document describes the initial Windows release foundation for Lepto Research Manager 1.0.0.

The release system is intentionally conservative. It prepares repeatable build, sidecar, PostgreSQL, updater, and GitHub draft-release scaffolding, but it is not production-certified until it passes clean Windows VM install, upgrade, update, uninstall, and reinstall testing.

## Discovered Architecture

- Repository root: `D:\JHR_data_storage`
- Frontend project: `frontend`
- `package.json`: `frontend/package.json`
- Tauri project: `src-tauri`
- Tauri version: Tauri 2 Rust crates, with `tauri-cli 2.11.4` available through the frontend package
- React/Vite build: `npm --prefix frontend run build`
- Tauri dev: `npm --prefix frontend run tauri -- dev`
- Tauri build: `npm --prefix frontend run tauri -- build`
- FastAPI entry point: `backend/app/main.py`, object `app`
- Packaged backend entry point: `backend/app/runtime/sidecar_main.py`
- Python dependency management: `backend/pyproject.toml`
- Database library: SQLAlchemy 2 with `psycopg`
- Migration framework: Alembic
- Existing migration command: `cd backend; alembic upgrade head`
- Development PostgreSQL: Docker Compose `postgres:16` on port `5432`
- Packaged PostgreSQL target: manually managed PostgreSQL configured through `DATABASE_URL`
- Existing native Tauri permissions: dialog folder chooser
- Added native Tauri plugins: shell sidecar, updater, process, single-instance
- Installer hooks: none. The installer copies the application only.
- Health endpoint: `GET /health`
- Version endpoint: `GET /version`
- Existing icon assets before this change: none
- Temporary icon source: `src-tauri/icons/icon.ico`
- Existing release scripts before this change: none

## Version

The initial release version is synchronized as `1.0.0` across:

- `frontend/package.json`
- `src-tauri/Cargo.toml`
- `src-tauri/tauri.conf.json`
- `backend/app/core/version.py`

Validate version consistency:

```powershell
.\scripts\verify-version.ps1
```

## Backend Sidecar

The backend is packaged with PyInstaller:

```powershell
.\scripts\build-fastapi-sidecar.ps1
.\scripts\prepare-tauri-sidecar.ps1
```

Expected release sidecar path:

```text
src-tauri\binaries\lepto-api-x86_64-pc-windows-msvc.exe
```

The packaged backend binds only to:

```text
127.0.0.1:18765
```

Development mode still uses the existing local FastAPI workflow and defaults to `127.0.0.1:8000`.

The release build script prepares the sidecar with Tauri's required Windows target-triple filename:

```text
src-tauri\binaries\lepto-api-x86_64-pc-windows-msvc.exe
```

## PostgreSQL

The Windows installer does not install, configure, start, stop, or uninstall PostgreSQL.

Install and manage PostgreSQL separately. The packaged FastAPI sidecar reads the same backend setting used in development:

```text
DATABASE_URL
```

If `DATABASE_URL` is not set, the packaged backend uses the development-compatible default:

```text
postgresql+psycopg://postgres:postgres@localhost:5432/jhr_records
```

That means the simplest manual setup is:

```text
Host: 127.0.0.1
Port: 5432
Database: jhr_records
User: postgres
Password: postgres
```

If you use different credentials, set a user or machine environment variable before launching the app:

```powershell
[Environment]::SetEnvironmentVariable(
  "DATABASE_URL",
  "postgresql+psycopg://<user>:<password>@127.0.0.1:<port>/<database>",
  "User"
)
```

Restart the app after changing this environment variable.

## Migrations

The packaged backend runs Alembic migrations on startup when `RELEASE_MODE=true`. A PostgreSQL advisory lock prevents concurrent migration execution.

For upgrades, create a logical backup before applying migrations. The first release scaffolding includes the migration lock and sidecar migration execution; clean-VM upgrade testing must still verify pre-update dump creation and retention.

## Tauri Startup

Development:

1. The Tauri window opens normally.
2. The frontend connects to the separately running backend on port `8000`.

Packaged release:

1. Single-instance plugin focuses an existing app instance.
2. Tauri launches the bundled `lepto-api` sidecar.
3. Tauri polls `GET /health`.
4. The main window is shown only after the backend reports ready.
5. On window shutdown, Tauri stops only the sidecar it started.

PostgreSQL is managed outside the installer.

## Updater

The Tauri 2 updater plugin is configured for GitHub Releases:

```text
https://github.com/ShakW101/JHR-data-storage/releases/latest/download/latest.json
```

The updater public verification key is stored only in:

```text
src-tauri\tauri.conf.json
plugins.updater.pubkey
```

The private key and password are never stored in the repository.

Initial releases are built as draft GitHub Releases by:

```text
.github/workflows/release-windows.yml
```

The app contains no private updater key. If the public key must ever be replaced, update only `plugins.updater.pubkey`.

## Required Signing-Key Checkpoint

Tauri project directory:

```text
D:\JHR_data_storage\frontend
```

Tauri CLI version:

```text
tauri-cli 2.11.4
```

Run this PowerShell command:

```powershell
npm --prefix frontend exec tauri -- signer generate --password "<NON_EMPTY_PASSWORD>"
```

Private key expected at:

```text
Printed by the Tauri signer command. Store it outside the repository.
```

Public key:

```text
Printed by the Tauri signer command. Insert only the public key into src-tauri\tauri.conf.json under plugins.updater.pubkey.
```

GitHub Actions secrets:

```text
TAURI_SIGNING_PRIVATE_KEY
TAURI_SIGNING_PRIVATE_KEY_PASSWORD
```

GitHub repository:

```text
ShakW101/JHR-data-storage
```

Verify private-key exclusion:

```powershell
git status --short
git check-ignore -v <path-to-private-key>
```

Do not paste the private key into chat, commit it, or store it in `.env`.

## Local Release Build

After replacing the updater public key and preparing signing secrets for CI:

```powershell
.\scripts\build-windows-release.ps1
```

The script verifies versions, builds the PyInstaller sidecar, prepares the Tauri sidecar binary, builds the React frontend, and runs the Tauri Windows build. PostgreSQL is not downloaded or bundled.

## Clean VM Test Required

Before publishing the first release, test on a clean Windows VM with PostgreSQL installed and configured manually. Verify installation, shortcuts, backend startup, migrations, record creation, PDF storage, CSV backups, update flow, uninstall preservation, and reinstall detection.

Do not describe the installer as production-ready until this VM test passes.

## Migrating Development Data Into Manual PostgreSQL

If the development database contains real records, export it before relying on an installed app:

```powershell
.\scripts\export-dev-database.ps1
```

This writes a custom-format PostgreSQL dump under `database-dumps\`, which is ignored by Git.

After your manually managed PostgreSQL service is installed and the target database exists, restore the dump:

```powershell
.\scripts\restore-dev-dump-to-manual-postgres.ps1 -DumpPath ".\database-dumps\<dump-file>.dump"
```

By default, the restore script targets:

```text
Host: 127.0.0.1
Port: 5432
Database: jhr_records
User: postgres
```

Pass `-HostName`, `-Port`, `-DatabaseName`, `-DatabaseUser`, `-Password`, or `-PostgresBin` if your PostgreSQL setup differs.

The restore script creates a pre-restore target database dump under:

```text
database-dumps\manual-restore-backups\
```

before replacing the target database contents.
