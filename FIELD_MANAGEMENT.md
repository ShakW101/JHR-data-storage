# Field Management

## Creating Categorical Fields

The field selector intentionally exposes only five doctor-friendly types:

- Text
- Number
- Date
- Category
- True/False

When Category is selected, the field dialog shows a category editor. Add rows for each category with:

- `option_value`: stable internal value
- `display_label`: user-facing label
- active/inactive state
- ordering controls

The backend trims values, rejects blanks, rejects duplicate option values, and rejects duplicate display labels case-insensitively. Active Category fields require at least one option. Category currently stores one selected value per record.

## Managing Existing Options

For categorical fields, the edit dialog lists active and inactive options with usage counts. You can add a new option, edit display label, edit display order, activate or deactivate, and delete only when usage count is zero.

Used options remain visible for historical records. Inactive options are not normally offered for new selections.

## Deletion Confirmation

Category deletion requires typing the category display label exactly.

Field deletion requires typing the field display name exactly. The dialog shows the field key, type, option count, and usage count. The backend repeats all usage checks before deleting.

## Audit

All metadata changes are written to `metadata_change_log`. For deleted fields or options, the audit row stores identifying details so the event remains understandable after the metadata row is gone.
