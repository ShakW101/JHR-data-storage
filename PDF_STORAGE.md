# Managed PDF Storage

JHR Record Manager stores record PDFs as managed copies. It does not keep or depend on the original local path selected by the user.

## Why Source Paths Are Not Used

Chrome deliberately hides real local file paths from web applications. A browser file chooser provides the selected file contents and the original filename, but not the full source path. The app uses that browser-compatible behavior in both Chrome and Tauri.

## User Workflow

1. Open a record.
2. Click `Choose PDF`.
3. Select one PDF.
4. Confirm storage when replacing an existing stored copy.
5. FastAPI validates the file and stores a managed copy.
6. The managed copy is named from the record identifier, for example `JHR-0001.pdf`.
7. The original source file is left unchanged.

The frontend intentionally uses storage wording such as `Store selected PDF`, `Storing PDF...`, `PDF stored successfully.`, `Replace PDF`, `Remove PDF`, and `Open PDF`.

## Storage Location

Default Windows location:

```text
D:\Lepto Research PDFs
```

Settings displays the current location, storage status, and stored PDF count. In Chrome, type or paste a backend-local folder path. In Tauri, the Settings page can use a native folder chooser for the storage location only.

The backend creates the directory when possible and verifies that it can write and remove a temporary file.

## Managed Filename

The managed filename is generated from the record identifier:

```text
JHR-0001 -> JHR-0001.pdf
```

Invalid Windows filename characters are replaced or rejected. Path traversal and absolute-path injection are rejected.

## Validation

FastAPI validates:

- `.pdf` extension
- MIME type where practical
- `%PDF-` file signature
- configurable size limit, default 50 MB
- destination path remains inside the configured storage directory

The file is streamed to a temporary file in the storage directory, hashed with SHA-256, then atomically moved into place.

## Replacement

When replacing a stored PDF, the existing managed copy is preserved while the new file is validated. The app replaces the final file only after validation succeeds. If validation or database update fails, the previous stored copy is preserved.

## Removal

`Remove PDF` deletes only the managed copy stored by the application and clears PDF metadata from the record. It does not affect the original source file.

## Missing Files

If someone manually moves or deletes a managed PDF outside the application, the record reports the PDF as missing. `Open PDF` is disabled and the user can choose the PDF again.

## Opening PDFs

Chrome opens:

```text
GET /records/{record_id}/pdf/content
```

in a new tab with `application/pdf`.

Tauri asks the local backend to open the managed PDF in the system reader:

```text
POST /records/{record_id}/pdf/open-system
```

That endpoint accepts only a record ID, resolves the managed path from PostgreSQL, verifies it is inside the storage directory, and uses the OS default reader.

## Existing External Paths

Old external `pdf_path` values are not treated as managed files. Choose the PDF again from the record page to store a managed copy. A bulk migration tool can be added later if needed.

## Changing Storage Directory

The storage directory cannot be changed while stored PDFs exist. This avoids leaving managed files behind. A future migration tool can copy files, verify checksums, update paths, and then retire old copies.

## Backup Implications

Back up both:

- PostgreSQL database
- configured managed PDF storage directory
