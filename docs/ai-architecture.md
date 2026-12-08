# BRIDGE AI Architecture (Stage 4, Unit 4.1)

## Provider Abstraction
- `AIProvider` (`backend/app/bridge_language/providers.py`) decouples BLOL from specific AI vendors.
- `GeminiAIProvider` (`backend/app/ai/gemini_provider.py`) implements `AIProvider` using the official `google-genai` Python SDK.

## Credential Paths
1. **BRIDGE-Managed:** Server-side `GEMINI_API_KEY` loaded via `Settings` (`SecretStr`, never logged or exposed to frontend).
2. **BYOK (Bring Your Own Key):** `GeminiAIProvider(..., credential_source="byok")` accepts a user-supplied key for isolated model discovery and execution.

## Dynamic Model Discovery
- `GeminiModelRegistry.discover_models(client)` queries `client.models.list()` and records actual model IDs, `supported_actions`, token limits, and inferred capabilities (`reasoning`, `structured_json`).
- No model ID is hardcoded as permanently available.

## Local Developer Setup
1. Obtain a Gemini API key from Google AI Studio.
2. Copy `.env.example` to `.env` and set `GEMINI_API_KEY=<your-key>`.
3. Never commit `.env` or print the key.
