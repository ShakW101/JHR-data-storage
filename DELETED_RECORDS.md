# Deleted Records

Deleted records use a two-stage lifecycle.

## Soft Deletion

Clicking `Delete` on an active record opens a confirmation dialog. Confirming sets the record's `is_deleted` flag and `deleted_at` timestamp. Field values, record identifier, managed PDF metadata, managed PDF file, and audit history are preserved.

Soft-deleted records are removed from the active Records table. The old `Show Deleted` checkbox has been removed so deleted records are not mixed into the active list.

## Deleted Records Dialog

The Records toolbar includes `Deleted Records`. It opens a modal dialog without navigating away from the Records page.

The dialog has its own deleted-record table with:

- Record identifier
- Deleted timestamp
- Days remaining before retention cleanup
- Concise summary values
- PDF status
- View, Restore, and Delete Permanently actions

Search, pagination, and sorting in this dialog operate only on deleted records.

If there are no deleted records, the dialog shows `No deleted records` with supporting text.

## Deleted Record Details

The `View` action switches the same dialog from the list to a read-only details view. The browser does not navigate and the main Records page remains behind the modal.

The details view shows:

- Record identifier
- Deleted timestamp
- Restore action
- Delete Permanently action
- Back to Deleted Records
- Condensed dynamic field values grouped by metadata-defined field group

Blank values are displayed as `-`. Details are read-only; there are no editable field controls.

## Editing Restriction

Deleted records cannot be edited. The details view shows:

```text
Restore this record before editing it.
```

To edit a deleted record, restore it first, then open it from the active Records table.

## PDF Behavior

Soft deletion does not remove the managed PDF.

While a record is deleted:

- Existing managed PDFs can be opened.
- PDF upload, replace, remove, and AI extraction controls are hidden.
- No new PDF can be attached.

Restoring the record restores the normal active-record PDF workflow.

## Restore

`Restore` calls the existing restore endpoint, clears `is_deleted`, clears `deleted_at`, preserves field values and PDF metadata, removes the row from the Deleted Records dialog, and returns the record to the active Records table.

## Permanent Deletion

`Delete Permanently` is available from the deleted-record table and the deleted-record details view. It always opens a confirmation dialog first.

Permanent deletion:

- Requires the record to already be soft-deleted.
- Removes record values.
- Removes record-specific audit rows that would otherwise block deletion through restrictive foreign keys.
- Writes a safe tombstone audit event to `metadata_change_log`.
- Removes the managed PDF file when it exists and its path can be verified through the managed PDF storage rules.
- Removes the record row.

Active records cannot be permanently deleted through the permanent-delete endpoint.

## Delete All

`Delete All` appears only inside the Deleted Records dialog. It is disabled when no deleted records exist.

The action permanently deletes every currently soft-deleted record in the database, including records not visible on the current page or current search result. It opens a confirmation dialog showing the total deleted-record count.

The backend uses a batched policy: each deleted record is processed through the same permanent-deletion service. The response reports requested, deleted, and failed counts with sanitized failure details.

## Thirty-Day Retention

Deleted records are retained for 30 days.

The backend constant is:

```python
DELETED_RECORD_RETENTION_DAYS = 30
```

Expiry is calculated in UTC:

```text
expires_at = deleted_at + 30 days
```

The backend returns `deleted_at`, `expires_at`, `days_remaining`, and `is_expired`. Browser time is not authoritative.

Records are eligible for automatic permanent deletion when:

```text
deleted_at <= current_time - 30 days
```

## Automatic Cleanup

Retention cleanup runs:

- During backend startup.
- Before serving the Deleted Records list.
- Periodically while the backend process is active, approximately once every 24 hours.

Cleanup timing is best effort. A record is not guaranteed to be purged at the exact second it expires; it is removed on the next cleanup run.

Automatic cleanup reuses the same permanent-deletion service as manual permanent deletion and Delete All.

## Auditing

Soft deletion and restoration continue to write `record_change_log` events.

Permanent deletion writes a safe tombstone to `metadata_change_log` with:

- Record identifier
- Deletion source
- Soft deletion timestamp
- Permanent deletion timestamp
- PDF deletion status

Retention cleanup writes a summary audit event with expired, deleted, and failed counts.

## Known Limitations

- Permanently removed records cannot be restored from the application UI.
- Record-specific audit rows are removed during permanent deletion because the current schema has restrictive foreign keys to `records`.
- The Delete All operation is batched, not fully atomic across all records.
- Automatic cleanup runs inside the FastAPI backend process and depends on the backend being started.
