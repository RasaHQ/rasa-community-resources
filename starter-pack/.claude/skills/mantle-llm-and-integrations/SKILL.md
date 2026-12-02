---
name: mantle-llm-and-integrations
description: >
  Configure integrations.yml — LLM model groups, providers, channels, and
  credentials — for a Rasa Mantle project. Use when changing the LLM/provider,
  adding channels, wiring API keys, or when validate fails with "'provider':
  Extra inputs are not permitted" or "'model_group': Field required".
---

# integrations.yml — model groups, channels, credentials

## Select the group in agent.yml

Rasa Pro 3.22.3 reads the orchestrator model group from `agent.yml`.

```yaml
orchestrator:
  model_group: orchestrator
```

Define that group in `integrations.yml`. Remove any old `llm:` block from the
integration file before validating the project.

```yaml
model_groups:
  - id: orchestrator
    models:
      - provider: openai
        model: gpt-4.1-mini
        api_key: ${OPENAI_API_KEY}
        temperature: 0.0

channels:
  rest:
    enabled: true
  inspector:
    enabled: true
```

- The `id` under `model_groups:` must match the `model_group:` reference.
- `temperature: 0.0` for orchestration — routing wants determinism.
- Alternative providers slot in at the group level (e.g.
  `provider: gemini`, `model: gemini-2.0-flash`,
  `api_key: ${GEMINI_API_KEY}`) — keep the same `orchestrator.model_group` reference.

## Credentials: `api_key: ${NAME}`, never `api_key_env`

Since 3.21.0.dev2, `validate_model_group_credentials`
(`rasa/shared/providers/model_group_validation.py`) checks every model group
during validate, training and client construction:

- `api_key_env` is rejected: `Model group 'orchestrator' uses 'api_key_env',
  which is no longer supported. Replace it with 'api_key: ${ENV_VAR_NAME}'.`
- Every sensitive value (`api_key`, the AWS keys, `client_id`,
  `client_secret` and the rest of `SENSITIVE_DATA` in
  `rasa/shared/constants.py`) must be exactly `${ENV_VAR_NAME}`. A literal
  key, a bare `$VAR`, a `${VAR:-default}` or an empty value fails.

The provider client expands the `${NAME}` reference from the environment when
it makes the call. Write the variable name inside `${...}`; quoting the whole value
is optional.

On 3.20 both `api_key: ${VAR}` and `api_key_env: VAR` worked; 3.21 removed
`api_key_env`. Older examples and generated code still show `api_key_env`; convert them by keeping
the variable name and changing only the key. The lint's `api-key-env` check
catches both the removed key and a malformed value.

## Speech credentials

For the built-in Deepgram engines below, export `DEEPGRAM_API_KEY`. Use
`deepgram_flux` for Flux recognition and `deepgram` for Nova recognition or
Aura speech synthesis.

Select the vendor by `name:` under the audio-carrying channel and set the
environment variable:

```yaml
channels:
  inspector:
    enabled: true
    asr:
      name: deepgram_flux
      language_map: {en: {model: flux-general-en}}
    tts:
      name: deepgram
      language_map: {en: {model: aura-2-andromeda-en}}
```

## Credentials — the three-layer resolution

Keys resolve **shell env → project `.env` → repo-root `.env`**, first hit
wins. Consequences:

1. Every variable referenced as `${VAR}` (in `api_key:` or any other
   field) MUST appear in `.env.example` with an empty value and
   a comment saying where to get it. A key the example never mentions is one a
   new user cannot discover — the failure surfaces later as a provider auth
   error that looks like a broken project.
2. Non-default keys (anything beyond `RASA_LICENSE`/`OPENAI_API_KEY`) also go
   in `pyproject.toml`:

   ```toml
   [tool.rasa-catalog]
   required-secrets = ["GEMINI_API_KEY"]
   ```

3. `.env` is gitignored, always. Only `.env.example` is committed. Never put
   a real value in any committed file — the lint scans for `sk-…` keys and
   JWT-shaped licences.

## Voice provider keys

Voice vendors are optional-by-design done right: name every key in
`.env.example` but make the runtime skip providers whose credentials are
absent, and say so ("the router skips providers it has no credentials for").
An agent that hard-fails on a missing optional key punishes the beginner.

## Verify

`python3 scripts/lint_mantle.py --check llm-model-group --check env-example
--check secret-hygiene`, then `make validate` with real credentials.
