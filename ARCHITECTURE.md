# Architecture

The application is metadata-driven. Generic code understands five user-facing storage kinds: Text, Number, Date, Category, and True/False. It does not know research-specific fields.

## Flow

1. The backend exposes field and group metadata through `/metadata/fields` and `/metadata/field-groups`.
2. The frontend groups active fields by `field_group`, sorts by group `display_order`, and renders controls by `field_type.storage_kind`.
3. Form submissions send `{ field_key, value }` pairs.
4. The backend reloads metadata and validates type, required/null behavior, numeric ranges, decimal places, uniqueness hooks, and category membership.
5. Values are stored in typed EAV tables.
6. Actual changes are written to `record_change_log`.

Metadata administration has its own audit stream in `metadata_change_log`. Group, field, and category changes are audited independently from record changes so deleted metadata can still be identified after the original row is gone.

## Field Groups

Field groups are first-class metadata. Users can create, rename, describe, activate/deactivate, reorder, and delete unused groups through the Groups screen. The initial group order is Patient Demographics, General, Antibiotics Given, Steroids Given, and Type of Deterioration.

Direct PostgreSQL insertion of a valid active group is supported: after metadata refresh, it appears in field create/edit selectors and dynamic record forms honor its `display_order`.

## Authentication Later

Version 1 is single-user and stores `changed_by = local_user`. API routers and service functions already pass a clear actor/change-source boundary so authentication and roles can later supply the actor.

## Desktop Boundary

Record PDF selection uses the browser-compatible HTML file input in both Chrome and Tauri. Tauri is not used to choose a record PDF.

Tauri may provide native help for choosing the managed PDF storage folder in Settings. The managed PDF itself is stored and validated by FastAPI. In Tauri, Open PDF asks the local backend to open the managed copy through the operating system default reader using only the record ID. In Chrome, Open PDF opens the backend PDF content endpoint in a new tab.

FastAPI never accepts an arbitrary source or destination path from the record PDF interface.

## Metadata Deletion Rules

Category options are deleted only when usage is zero in `record_values.single_option_id`. The backend checks usage in the delete transaction, and restrictive foreign keys protect against races.

Fields are permanently deleted only when no `record_values` rows reference them. Unused options are deleted with the unused field. Fields with record data must be deactivated instead.

Groups are permanently deleted only when no `field_definitions` rows reference them. Groups with fields must have those fields moved first or be deactivated.
