# OpenAI API Key Configuration

This stage only configures and tests an OpenAI API key. It does not implement PDF analysis, prompt generation, AI extraction, structured responses, automatic form filling, model selection, cost tracking, or an Extract Data with AI button.

No PDF, record data, metadata descriptions, or patient information is sent to OpenAI during API-key configuration or connection testing.

## Creating A Key

Create an API key from your OpenAI account or project settings. OpenAI shows the complete key only when it is first created, so keep it available long enough to paste it into the application.

Use a placeholder format in notes or documentation:

```text
<YOUR_OPENAI_API_KEY>
```

Do not put a real key in `.env`, source code, screenshots, Git, documentation, or test fixtures.

## Saving The Key

Open Settings > OpenAI API.

When no key is configured, the page shows:

```text
Status: Not configured
```

Paste the key into the password input and choose Save API key. The frontend sends the key once to the local FastAPI backend and then clears the input.

The saved key is not preloaded back into the browser and cannot be revealed later.

## Secure Storage

The backend stores the full key in Windows Credential Manager through Python `keyring`.

Stable credential identifiers:

```text
Service: JHRRecordManager.OpenAI
Account: openai_api_key
```

The credential reference stored in PostgreSQL is:

```text
JHRRecordManager.OpenAI:openai_api_key
```

## PostgreSQL Metadata

PostgreSQL stores only safe metadata in `openai_settings`, including:

- whether a key is configured
- secure credential reference
- last four characters
- configured and replacement timestamps
- last tested timestamp
- test status
- sanitized test error code and message

PostgreSQL does not store:

- the complete API key
- encrypted key material
- authorization headers
- OpenAI response bodies
- frontend input contents

## Replacing The Key

Choose Replace API key. The old key is never displayed. Enter a new key and save it. The backend stores the new key through Windows Credential Manager first, then updates safe PostgreSQL metadata and clears the old test result.

If secure storage fails, the old key is kept where technically possible and the UI shows a sanitized error.

## Testing The Key

Choose Test connection. The frontend does not send the saved key again. The backend retrieves the key from secure storage and makes a minimal authenticated OpenAI models-list request.

The test sends:

```text
GET /v1/models
Authorization: Bearer <stored key>
```

The test does not send PDFs, record values, metadata descriptions, prompts, patient information, or field data.

A successful test means only:

```text
The key was authenticated successfully.
```

It does not guarantee:

- sufficient billing credits
- access to every model
- access to a future selected extraction model
- successful PDF analysis
- successful extraction

## Removing The Key

Choose Remove API key and type:

```text
REMOVE
```

The backend removes the credential from secure storage, clears safe metadata, and preserves sanitized audit history.

## Browser And Tauri Flow

Chrome and Tauri use the same backend endpoints:

```text
Settings input
  -> FastAPI /settings/openai/api-key
  -> Windows Credential Manager
```

The frontend never calls OpenAI directly and never stores the saved key in local storage, session storage, cookies, query parameters, or Tauri storage.

Future AI actions should follow this shape:

```text
React action
  -> FastAPI
  -> secure credential retrieval
  -> OpenAI API
```

## Log And Audit Redaction

Sensitive keys such as `api_key`, `authorization`, `openai_api_key`, `token`, and `secret` are treated as redacted fields.

Audit entries may include:

- action
- timestamp
- actor
- last four characters
- sanitized test status
- sanitized error code

Audit entries must not include:

- complete API key
- key prefix
- authorization header
- OpenAI response body
- Credential Manager payload

## Troubleshooting

### Secure Storage Unavailable

If Settings shows:

```text
Secure credential storage is unavailable on this system.
```

check that Windows Credential Manager is available for the user account running FastAPI. The app fails closed and does not fall back to plaintext files or plaintext PostgreSQL storage.

### Credential Missing

If PostgreSQL says a key was configured but Windows Credential Manager no longer has it, the backend reconciles the status to not configured and asks you to configure a key again.

### Invalid Or Revoked Key

If the test says the key could not be authenticated, create or copy a valid key from OpenAI and use Replace API key. The app does not automatically delete a failed key.

### Network Or Service Failure

Network, timeout, rate-limit, permission, and OpenAI service errors are reported with sanitized messages. Try again after checking internet access and OpenAI service availability.
