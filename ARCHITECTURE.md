# Architecture

The application is metadata-driven. Generic code understands five user-facing storage kinds: Text, Number, Date, Category, and True/False. It does not know research-specific fields.

## Flow

1. The backend exposes field and group metadata through `/metadata/fields` and `/metadata/field-groups`.
2. The frontend groups active fields by `field_group`, sorts by group `display_order`, and renders controls by `field_type.storage_kind`.
3. Form submissions send `{ field_key, value }` pairs.
4. The backend reloads metadata and validates type, required/null behavior, numeric ranges, decimal places, uniqueness hooks, and category membership.
5. Values are stored in typed EAV tables.
6. Actual changes are written to `record_change_log`.

Records-page filters follow the same metadata boundary. React offers filters for active Text, Number, Category, and True/False fields from `/metadata/fields`; Date fields are not shown until a dedicated date-range UI exists. FastAPI validates each submitted filter against current metadata and applies server-side SQL filters with AND across fields and OR within selected Category options.

Metadata administration has its own audit stream in `metadata_change_log`. Group, field, and category changes are audited independently from record changes so deleted metadata can still be identified after the original row is gone.

Descriptions are required on field groups, field definitions, and field options. They are treated as semantic research context for future extraction workflows, not as validation rules or prompts. The `/metadata/description-status` endpoint reports active metadata with missing descriptions or `TODO:` placeholders so the UI can flag items needing review before any future AI extraction feature is enabled.

## Field Groups

Field groups are first-class metadata. Users can create, rename, describe, activate/deactivate, reorder, and delete unused groups through the Groups screen. The initial group order is Patient Demographics, General, Antibiotics Given, Steroids Given, and Type of Deterioration.

Direct PostgreSQL insertion of a valid active group is supported: after metadata refresh, it appears in field create/edit selectors and dynamic record forms honor its `display_order`.

Direct metadata insertion must include a non-empty description for groups, fields, and category options. Database checks reject blank descriptions, while placeholder descriptions are accepted only so they can be tracked and reviewed through the completeness endpoint.

## Authentication Later

Version 1 is single-user and stores `changed_by = local_user`. API routers and service functions already pass a clear actor/change-source boundary so authentication and roles can later supply the actor.

## Desktop Boundary

Record PDF selection uses the browser-compatible HTML file input in both Chrome and Tauri. Tauri is not used to choose a record PDF.

Tauri may provide native help for choosing the managed PDF storage folder in Settings. The managed PDF itself is stored and validated by FastAPI. In Tauri, Open PDF asks the local backend to open the managed copy through the operating system default reader using only the record ID. In Chrome, Open PDF opens the backend PDF content endpoint in a new tab.

FastAPI never accepts an arbitrary source or destination path from the record PDF interface.

## OpenAI Configuration Boundary

The frontend never calls OpenAI directly and never stores a saved API key. Settings sends a newly entered key once to FastAPI over the local backend API; FastAPI stores the secret in Windows Credential Manager through Python `keyring` using service `JHRRecordManager.OpenAI` and account `openai_api_key`.

PostgreSQL stores only safe metadata in `openai_settings`: configured status, credential reference, last four characters, timestamps, and sanitized test results. Backend integration code under `app.integrations.openai` is the only layer that can retrieve the full key.

The current OpenAI test path performs only an explicit user-triggered authentication check through the OpenAI model-list endpoint. It sends no PDFs, record values, metadata descriptions, prompts, or patient information. Future AI extraction should reuse the backend client factory rather than constructing clients in route handlers.

## AI Prompt Generation

AI extraction prompt generation is backend-only. `ExtractionPromptBuilder` owns the canonical introduction, dynamic metadata section formatting, dynamic JSON-template generation, and closing instruction. React only calls `/ai/extraction-prompt` and copies or previews the returned prompt.

`ExtractionPromptService` coordinates metadata loading, description-completeness checks, deterministic prompt generation, SHA-256 checksums, metrics, and process-memory caching. The cache is keyed by `metadata_state.metadata_revision`; metadata-service mutations bump that revision and invalidate the in-memory prompt after successful commits.

Prompt generation does not read record values, PDF metadata, OpenAI API keys, filesystem paths, or user data, and it does not call OpenAI.

Custom researcher instructions are stored in `ai_prompt_settings` and loaded by `ExtractionPromptService` during prompt generation. When enabled, the builder inserts them after the dynamic JSON structure and before the final JSON-only command with a hardcoded response-integrity wrapper. Blank instructions use the old prompt path and omit the section completely. Saving or clearing instructions bumps the canonical prompt revision and invalidates the prompt cache after commit.

## AI PDF Extraction

AI PDF extraction is available only on the Create Record page. React holds the selected PDF as a temporary `File` object and sends it to FastAPI only after the user clicks `Extract Data with AI`. The frontend does not send the OpenAI key, prompt text, model, schema, reasoning effort, or metadata descriptions.

FastAPI coordinates extraction through backend-only services:

- `ExtractionPromptService` supplies the canonical cached prompt and checksum.
- `ExtractionSchemaBuilder` builds the strict JSON Schema from active metadata, including the top-level `number_of_cases` and `cases` wrapper.
- `OpenAISettingsService` retrieves the API key from secure storage.
- `OpenAIFileService` uploads the PDF with `purpose="user_data"`, calls Responses, and deletes the temporary OpenAI file.
- `ExtractionResponseValidator` validates wrapper shape, case count, case list length, per-case field keys, and returned values against live metadata before the form is populated.

The Responses call uses `gpt-5.4`, medium reasoning, PDF detail `auto`, `max_output_tokens=4000`, and `store=false`. Number fields are extracted as decimal strings and validated with `Decimal` so meaningful zeros are preserved. A PDF may return zero, one, or multiple cases, with a hard maximum of 50 cases per extraction response.

The Create Record page keeps extracted case batches only in page memory. Zero-case results show a dialog and do not populate the form. One-case results load `cases[0]` into the existing form. Multi-case results are reviewed one at a time; non-final cases can be saved before advancing or discarded without creating a record. Selecting a different PDF clears the old batch and extracted form values immediately.

Audit rows for extraction store only safe operational metadata such as model, reasoning effort, metadata revision, prompt SHA-256, counts, warnings, token usage, duration, and cleanup status. They do not store PDF bytes, prompt text, extracted patient values, API keys, authorization headers, or raw OpenAI responses.

## Metadata Deletion Rules

Category options are deleted only when usage is zero in `record_values.single_option_id`. The backend checks usage in the delete transaction, and restrictive foreign keys protect against races.

Fields are permanently deleted only when no `record_values` rows reference them. Unused options are deleted with the unused field. Fields with record data must be deactivated instead.

Groups are permanently deleted only when no `field_definitions` rows reference them. Groups with fields must have those fields moved first or be deactivated.

Description changes are audited as metadata changes. Migration-populated descriptions use explicit audit actions so the source of generated descriptions can be distinguished from later manual edits.
