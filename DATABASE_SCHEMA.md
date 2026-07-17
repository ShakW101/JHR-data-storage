# Database Schema

```mermaid
erDiagram
  records ||--o{ record_values : has
  field_groups ||--o{ field_definitions : groups
  field_types ||--o{ field_definitions : types
  field_definitions ||--o{ field_options : configures
  field_definitions ||--o{ record_values : stores
  field_options ||--o{ record_values : category_option
  records ||--o{ record_change_log : audits
  field_definitions ||--o{ record_change_log : audits_field
  field_definitions ||--o{ metadata_change_log : audited_by
  field_groups ||--o{ metadata_change_log : audited_by

  records {
    uuid id PK
    string record_identifier UK
    text pdf_path
    string pdf_filename
    string pdf_original_filename
    timestamp pdf_stored_at
    int pdf_file_size_bytes
    string pdf_checksum_sha256
    string pdf_status
    timestamp created_at
    timestamp updated_at
    timestamp deleted_at
    boolean is_deleted
    int version
  }

  field_definitions {
    uuid id PK
    string field_key UK
    string display_name
    text description
    uuid field_type_id FK
    uuid field_group_id FK
    boolean is_required
    boolean allow_null
    boolean is_active
    int display_order
    numeric minimum_value
    numeric maximum_value
    int decimal_places
    boolean show_in_table
    boolean is_searchable
    boolean is_filterable
  }

  field_groups {
    uuid id PK
    string group_key UK
    string display_name
    text description
    int display_order
    boolean is_active
  }

  field_options {
    uuid id PK
    uuid field_definition_id FK
    string option_value
    string display_label
    text description
    int display_order
    boolean is_active
  }

  record_values {
    uuid id PK
    uuid record_id FK
    uuid field_definition_id FK
    text text_value
    numeric number_value
    boolean boolean_value
    date date_value
    uuid single_option_id FK
  }

  metadata_change_log {
    uuid id PK
    string entity_type
    uuid entity_id
    string entity_key
    string action
    jsonb old_value_json
    jsonb new_value_json
    timestamp changed_at
    string changed_by
    string change_source
  }

  app_settings {
    string setting_key PK
    text setting_value
    timestamp updated_at
  }

  openai_settings {
    uuid id PK
    string provider UK
    string credential_reference
    boolean configured
    string key_last_four
    timestamp configured_at
    timestamp last_replaced_at
    timestamp last_tested_at
    string test_status
    string last_test_error_code
    text last_test_error_message
    timestamp created_at
    timestamp updated_at
  }

  ai_prompt_settings {
    int id PK
    text custom_instructions
    boolean custom_instructions_enabled
    int custom_instructions_revision
    string custom_instructions_sha256
    timestamp created_at
    timestamp updated_at
  }

  metadata_state {
    int id PK
    int metadata_revision
    timestamp updated_at
  }
```

Deletion is restrictive for research data. Records are soft-deleted. Fields and options that have values should be deactivated rather than deleted.

`metadata_change_log` intentionally has no foreign key to metadata rows. This lets deletion audit entries survive after an unused field or option is permanently removed.

The only supported field types are `text`, `number`, `date`, `category`, and `boolean`. `number_value` is PostgreSQL `NUMERIC`, so both whole-number and decimal values use exact decimal-compatible storage. Category currently stores one selected option via `single_option_id`.

Descriptions are mandatory metadata on `field_groups`, `field_definitions`, and `field_options`. The current constraints enforce non-null, non-blank descriptions with `length(btrim(description)) > 0`. These descriptions provide future AI-extraction context but do not trigger AI processing by themselves. Placeholder descriptions beginning with `TODO:` are allowed by the database and reported by `/api/metadata/description-status` for manual review.

Field groups are ordered by `display_order` and then display name. The initial groups are `patient_demographics`, `general`, `antibiotics_given`, `steroids_given`, and `type_of_deterioration`. A group can be permanently deleted only when no field definitions reference it; otherwise fields must be moved or the group deactivated.

For managed PDFs, `records.pdf_path` refers only to the application-managed copy in the configured storage directory. It must not be treated as the original source path selected by the user. `app_settings` currently stores `pdf_storage_directory`.

`openai_settings` stores only non-secret OpenAI API-key metadata. The complete API key is not stored in PostgreSQL; it is stored through Windows Credential Manager via Python `keyring` using service `JHRRecordManager.OpenAI` and account `openai_api_key`. Safe metadata includes configured status, credential reference, last four characters, timestamps, and sanitized test errors.

`ai_prompt_settings` stores researcher-defined custom extraction instructions. The enabled flag is derived by the backend and constrained so enabled instructions cannot be blank. Audit rows store checksums and counts, not the full instruction text.

`metadata_state` stores a singleton canonical prompt revision used by the backend AI extraction prompt cache. Metadata changes and custom-instruction changes both bump this revision. The generated prompt itself is not stored in PostgreSQL.
