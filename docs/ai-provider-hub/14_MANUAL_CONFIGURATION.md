# 14 — Manual Configuration (Render, Vercel & Neon)

1. **Generate a 32-byte encryption master key** (run locally, never commit):
   ```bash
   python -c "import secrets, base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
   ```
2. **Render (Backend Environment Variables):**
   - `BRIDGE_BYOK_ENABLED=true`
   - `BRIDGE_AI_ENCRYPTION_MASTER_KEY=<generated-key>`
   - `BRIDGE_AI_ENCRYPTION_KEY_VERSION=1`
   - `BRIDGE_AI_CATALOGUE_CACHE_TTL_SECONDS=3600`
   - `BRIDGE_AI_REQUEST_TIMEOUT_SECONDS=45`
   - `BRIDGE_AI_MAX_CONCURRENT_REQUESTS=12`
3. **Neon / PostgreSQL Migration:**
   Run `alembic upgrade head` against your Neon `DATABASE_URL` to apply `0003_add_ai_provider_hub`.
4. **Vercel (Frontend):**
   No new `VITE_*` secrets are needed. `VITE_API_BASE_URL` remains `https://bridge-1-dsz5.onrender.com/api/v1`.
