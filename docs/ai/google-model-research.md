# Google Model Catalogue Research (2026-12-08)

## Official Sources
- https://aistudio.google.com/docs/models
- https://ai.google.dev/gemini-api/docs/models
- https://ai.google.dev/gemini-api/docs/deprecations
- https://googleapis.github.io/python-genai/

## Public Catalogue vs. Project-Specific API Access
Google's public catalogue lists Gemini 4 (`gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-argon`, `gemini-4-carbon`), Gemini 3 (`gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.6-flash`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`), legacy Gemini 2.5 (`gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-2.5-flash-lite`), and Gemma (`gemma-4-26b-a4b-it`, `gemma-4-31b-it`).

**Observed Key-Specific Behaviour (`2026-12-08`):**
- `client.models.list()` returned **28** models.
- `models/gemini-2.5-flash` was listed by `models.list()`, but returned `404 NOT_FOUND` ("no longer available to new users") when invoked.
- Therefore: **DISCOVERED != QUALIFIED != LIVE-VERIFIED**.
