# 15 — Known Limitations

1. **Runtime-Secret Master Key:** `BRIDGE_AI_ENCRYPTION_MASTER_KEY` is a runtime environment secret on Render, not a hardware-backed KMS/HSM.
2. **Explicitly Deferred Endpoints:** Custom OpenAI-compatible base URLs and self-hosted endpoints are deferred as specified.
3. **Live Provider Tests:** Anthropic and OpenRouter adapters were verified against mocked HTTP transports (`httpx.MockTransport`), and Gemini adapter was verified with a mocked `google-genai` client; live Anthropic/OpenRouter keys were not exercised in this environment.
4. **Database Integration:** Full PostgreSQL migration (`0003_add_ai_provider_hub`) was verified via `alembic upgrade head --sql`; live Neon migration must be run manually.
