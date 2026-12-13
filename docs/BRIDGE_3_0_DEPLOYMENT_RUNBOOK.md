# BRIDGE 3.0 — Deployment & Migration Runbook (Vercel + Render + Neon + Object Storage)

## 1. Existing API Web Service (Render)
Keep `render.yaml` (`uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`).

### Required Environment Variables
- **Core:** `ENVIRONMENT=production`, `DATABASE_URL` (Neon pooled URL), `BRIDGE_JWT_SECRET_KEY`, `GEMINI_API_KEY`, `BRIDGE_CORS_ORIGINS`
- **BYOK (AI Model Hub):**
  - `BRIDGE_BYOK_ENABLED=true`
  - `BRIDGE_AI_ENCRYPTION_MASTER_KEY=<32-byte-base64>`
- **Persistent Object Storage (Required in Production):**
  - `STORAGE_BACKEND=s3`
  - `S3_ENDPOINT_URL=<e.g. https://<account_id>.r2.cloudflarestorage.com>`
  - `S3_BUCKET=<bucket-name>`
  - `S3_REGION=auto`
  - `S3_ACCESS_KEY_ID=<key-id>`
  - `S3_SECRET_ACCESS_KEY=<secret>`
- **Workflow Dispatch (Optional Render Workflows Service):**
  - `WORKFLOW_BACKEND=inline_async` (default durable DB-backed async task) OR `render_workflows`
  - If `render_workflows`: `RENDER_API_KEY`, `RENDER_WORKFLOW_SLUG`
- **Hybrid Retrieval Flag:** `BRIDGE_HYBRID_RETRIEVAL_ENABLED=true`

## 2. Database Migrations (Neon PostgreSQL)
Run `alembic upgrade head` (applies `0001` through `0004_add_analysis_jobs`).

## 3. Migrating Existing Local Uploads to S3/R2
1. Dry-run first: `python scripts/migrate_local_storage_to_s3.py`
2. Apply after reviewing report: `python scripts/migrate_local_storage_to_s3.py --apply`
(Never deletes local files automatically.)

## 4. Separate Render Workflows Service Setup (Manual Dashboard / CLI)
Render Workflows cannot be declared directly in `render.yaml` Blueprint yet. To run workflows in a separate Render Workflow Service:
1. Create a new **Workflows** service in Render Dashboard pointing to this repository.
2. Python version: `3.11+` (`3.14` supported by API; check `render` SDK compatibility).
3. Build command: `pip install -r requirements.txt render`
4. Start command: `python -m app.workflows.render_app` (with `PYTHONPATH=backend` and the same `DATABASE_URL`, `STORAGE_BACKEND`/`S3_*`, `GEMINI_API_KEY`, and `BRIDGE_AI_ENCRYPTION_MASTER_KEY` env vars).
