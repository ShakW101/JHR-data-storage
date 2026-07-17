# AI Extraction Prompt

The JHR Record Manager can generate a reusable AI extraction prompt from current metadata. Copying or previewing the prompt does not send the prompt, PDFs, records, metadata descriptions, or patient data to OpenAI. The New Record AI extraction workflow reuses this same canonical prompt when the user explicitly sends a selected PDF for extraction.

## Prompt Design

The generated prompt has three required parts and one optional custom-instructions part.

Part A: canonical hardcoded introduction and extraction rules.

The introduction and general extraction rules are canonical application text. They live in `backend/app/ai/extraction_prompt_builder.py` as `EXTRACTION_PROMPT_INTRODUCTION`. These rules explain zero/one/multiple case identification, JSON-only output, no Markdown, no guessing, missing-value behavior, category scoping, number formatting, date formatting, True/False output, and text output.

Part B: dynamic metadata section.

The metadata section is dynamically generated from active groups, fields, and field-specific category options. It includes group names and descriptions, field names, stable field keys, field descriptions, user-facing field types, and active category values with field-specific descriptions.

Part C: dynamic JSON template and canonical closing instruction.

The JSON template is dynamically generated as a wrapper object with `number_of_cases` and `cases`. Every included metadata field key appears exactly once inside each case object with a `null` value. When custom instructions are disabled, the closing instruction is canonical application text in `EXTRACTION_PROMPT_CLOSING_TEMPLATE`.

Part D: optional researcher-specific extraction instructions.

When active, custom instructions are inserted after the required JSON structure and before the final response command. The wrapper tells the model to ignore any custom instruction that changes the response format, field keys, field types, allowed categories, or JSON parseability.

The prompt format version is `2`. The prompt cache includes this version so a previously generated flat-record prompt is not reused after deployment.

## Metadata Source

Prompt metadata is loaded by `ExtractionMetadataService` in `backend/app/ai/extraction_prompt_service.py`.

Only active groups, active fields, active field types, and active category options are included. Record values, PDF metadata, local file paths, OpenAI API keys, user information, timestamps, database IDs, and metadata revision numbers are not included in the prompt text.

Ordering is deterministic:

- groups: `display_order`, `display_name`, `id`
- fields: `display_order`, `display_name`, `id`
- category options: `display_order`, `display_label`, `id`

User-facing field type labels are:

- Text
- Number
- Date
- Category
- True/False

## Description Completeness

Prompt generation reuses the metadata description-completeness service. Generation is blocked when any active included group, field, or category option has a missing, blank, whitespace-only, or `TODO:` placeholder description.

The API returns `AI_PROMPT_METADATA_INCOMPLETE` and does not generate a partial prompt.

## Category Scoping

Category option descriptions are scoped to their owning field. If two fields both have a stored value such as `Yes`, each `Yes` value is explained under its own field. The prompt instructs the model to return stored category values, not display labels.

Display labels are included only when they differ from stored values.

## Cache And Metadata Revision

The backend keeps the completed prompt in process memory only. It is not stored in PostgreSQL.

`metadata_state.metadata_revision` tracks prompt-relevant changes. Metadata edits and custom-instruction changes both bump this canonical prompt revision. The cache records the revision used to generate the prompt.

Initial process state:

```text
is_generated = false
regeneration_required = true
```

After successful generation:

```text
is_generated = true
regeneration_required = false
metadata_revision = current metadata revision
```

Backend restart creates an empty cache state and requires prompt generation again.

## Invalidation Rules

Prompt cache invalidates after successful metadata changes to:

- groups
- fields
- category options
- group ordering
- field movement between groups
- display names
- descriptions
- active state
- category labels and descriptions
- AI extraction custom instructions

Prompt cache does not invalidate for:

- record creation or editing
- record deletion
- PDF storage
- PDF opening
- CSV export
- OpenAI API-key changes
- search
- pagination
- unrelated settings

The prompt-format version is also part of cache validity. A code release that changes the canonical response shape forces regeneration even if metadata did not change.

## API Endpoints

```text
GET  /ai/extraction-prompt
GET  /ai/extraction-prompt/status
POST /ai/extraction-prompt/regenerate
```

The status endpoint does not return the prompt text.

## Clipboard Behavior

The Records page has a `Copy AI Prompt` button. The frontend calls the backend prompt endpoint, receives the completed canonical prompt, and copies that exact string to the clipboard.

The frontend does not build, append, cache, or reorder prompt content.

If clipboard access fails, the UI shows a read-only prompt preview dialog with:

- full prompt text
- generated time
- metadata revision
- cached/regenerated status
- checksum
- character count
- group count
- field count
- category-option count

## Example Shape

```text
<canonical introduction and rules>

---

## Group: <dynamic group display name>

### Group description

<dynamic group description>

### Field

Name: <dynamic field display name>
Key: `<dynamic field key>`
Description: <dynamic field description>
Type: <Text | Number | Date | Category | True/False>

Allowed categories:

- Value: `<stored option value>`
  Description: <field-specific option description>

---

## Required JSON structure

{
  "number_of_cases": 1,
  "cases": [
    {
      "<dynamic_field_key>": null
    }
  ]
}

Ensure that number_of_cases exactly equals the number of objects in cases.

Return only the completed JSON object.
```

## Future Reuse

Future AI-assisted record creation should call `ExtractionPromptService.get_prompt()` directly from backend code. It should not make an internal HTTP request and should not duplicate prompt-generation logic.
