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

## 4. Render Workflows Service (Blueprint `type: workflow`)
Render Blueprints (`render.yaml`) support `type: workflow` directly (without a service-level `plan` field; compute plans are configured in code via the `render>=1.14.0` SDK):
1. `render.yaml` defines `bridge-workflows` (`type: workflow`, `runtime: python`, `region: oregon`, `buildCommand: pip install -r requirements.txt`, `startCommand: PYTHONPATH=backend python -m app.workflows.render_app`).
2. Set `DATABASE_URL`, `GEMINI_API_KEY`, `BRIDGE_AI_ENCRYPTION_MASTER_KEY`, and `S3_*` on `bridge-workflows`, and set `WORKFLOW_BACKEND=render_workflows`, `RENDER_API_KEY`, and `RENDER_WORKFLOW_SLUG=bridge-workflows` on `bridge-backend`.
