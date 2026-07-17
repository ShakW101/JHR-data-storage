# AI Custom Extraction Instructions

Custom extraction instructions let researchers add natural-language guidance that applies across fields. They are useful for cross-field relationships, dataset conventions, updated clinical interpretation, terminology used in newer publications, and rules for mapping evidence to existing fields.

Examples:

```text
If a paper reports both male and female patients as part of the same case group, set sex to FM.
```

```text
Do not classify respiratory distress at initial admission as tod_respiratory_distress_or_ards unless the report indicates that it appeared or worsened after antibiotic administration.
```

Custom instructions may guide how information is extracted, interpreted, derived, or mapped to existing fields.

Custom instructions cannot change the required JSON response, field keys, field types, allowed category values, or any other part of the response contract required by the software.

## Where They Appear

When active, custom instructions are inserted near the end of the canonical AI extraction prompt:

```text
Introduction
Dynamic groups, fields, and category descriptions
Required JSON structure
Researcher-specific extraction instructions
Final JSON-only command
```

They appear after all metadata and after the JSON template so the model already knows the valid fields, categories, and required structure before reading researcher guidance. The final command, `Return only the completed JSON object.`, remains the last instruction.

When instructions are blank, whitespace-only, or cleared, the entire custom-instructions section is omitted. No heading, markers, placeholder, or extra separator is added.

## Response Integrity

The prompt wrapper tells the model to ignore custom instructions that ask for:

- explanations, notes, summaries, reasoning, Markdown, or code fences
- text before or after the JSON
- additional, renamed, or removed JSON keys
- multiple JSON objects
- invalid field types
- invalid category values
- comments inside JSON
- any response-format change that would prevent safe parsing

Structured Outputs and backend validation remain authoritative. Custom instructions do not change the JSON Schema, add fields, remove fields, or add category values.

## Settings Workflow

Use **Settings > AI Extraction Custom Instructions**.

- `Save instructions` stores the normalized text explicitly.
- `Clear instructions` disables the feature after confirmation.
- Meaningful text sets status to `Active`.
- Blank or whitespace-only text behaves like clearing and sets status to `Not configured`.
- Unsaved edits are not sent to OpenAI and do not invalidate the prompt cache.

Line endings are normalized to `\n`, leading and trailing whitespace is trimmed, internal paragraphs are preserved, and the maximum length is 10,000 characters.

## Storage And Revisions

PostgreSQL stores the singleton `ai_prompt_settings` row:

- `custom_instructions`
- `custom_instructions_enabled`
- `custom_instructions_revision`
- `custom_instructions_sha256`
- timestamps

The enabled flag is derived by the backend. The frontend sends only text.

Saving or clearing meaningful changes bumps the canonical prompt revision in `metadata_state.metadata_revision` and invalidates the in-memory prompt cache after commit. Loading or typing unsaved text does not invalidate the cache.

## Copy Prompt And PDF Extraction

Both `Copy AI Prompt` and PDF extraction use the same backend `ExtractionPromptService`. The frontend never concatenates custom instructions itself.

For the same prompt revision:

```text
Copied prompt = Prompt sent to OpenAI during PDF extraction
```

## Privacy And Audit

The Settings page returns saved instructions so they can be edited locally. The full text is not placed in URLs, browser storage, ordinary logs, or metadata audit rows.

Audit rows store safe metadata such as enabled status, character count, revision, and SHA-256 checksum. They do not store the full custom-instructions text.

Custom instructions are sent to OpenAI only as part of the canonical prompt during an explicit AI PDF extraction request.
