# Architecture

The application is metadata-driven. Generic code understands storage kinds such as integer, decimal, text, boolean, date, single category, and multiple category. It does not know research-specific fields.

## Flow

1. The backend exposes field metadata through `/metadata/fields`.
2. The frontend groups active fields by `field_group` and renders controls by `field_type.storage_kind`.
3. Form submissions send `{ field_key, value }` pairs.
4. The backend reloads metadata and validates type, required/null behavior, ranges, decimal places, uniqueness hooks, and category membership.
5. Values are stored in typed EAV tables.
6. Actual changes are written to `record_change_log`.

Metadata administration has its own audit stream in `metadata_change_log`. Field and category changes are audited independently from record changes so deleted metadata can still be identified after the original row is gone.

## Authentication Later

Version 1 is single-user and stores `changed_by = local_user`. API routers and service functions already pass a clear actor/change-source boundary so authentication and roles can later supply the actor.

## Desktop Boundary

Tauri only handles native PDF actions:

- choose a PDF through a native dialog
- check whether a stored path exists
- open a stored path through the OS default application

FastAPI stores the path; it does not open files.

## Metadata Deletion Rules

Category options are deleted only when usage is zero across both `record_values.single_option_id` and `record_value_options.field_option_id`. The backend checks usage in the delete transaction, and restrictive foreign keys protect against races.

Fields are permanently deleted only when no `record_values` rows reference them. Unused options are deleted with the unused field. Fields with record data must be deactivated instead.
