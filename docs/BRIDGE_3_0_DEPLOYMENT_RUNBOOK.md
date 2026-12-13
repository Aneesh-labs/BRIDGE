# BRIDGE 3.0 — Deployment & Migration Runbook (Vercel + Render + Neon PostgreSQL)

## 1. Existing API Web Service (Render)
Keep `render.yaml` (`uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port $PORT`).

### Required Environment Variables
- **Core:** `BRIDGE_ENVIRONMENT=production` (or `ENVIRONMENT=production`), `DATABASE_URL` (Neon pooled URL), `BRIDGE_JWT_SECRET_KEY`, `GEMINI_API_KEY`, `BRIDGE_CORS_ORIGINS`
- **BYOK (AI Model Hub):**
  - `BRIDGE_BYOK_ENABLED=true`
  - `BRIDGE_AI_ENCRYPTION_MASTER_KEY=<32-byte-base64>`
- **PostgreSQL File Storage (Required in Production):**
  - `BRIDGE_FILE_STORAGE_BACKEND=postgres` (production fails closed if set to `local`)
  - `BRIDGE_MAX_UPLOAD_BYTES=20971520` (default 20 MiB)
  - `BRIDGE_MAX_USER_STORAGE_BYTES=104857600` (default 100 MiB)
  - `BRIDGE_UPLOAD_CONCURRENCY=4`
  - `BRIDGE_DOWNLOAD_CONCURRENCY=8`
- **Workflow Dispatch (Render Workflows Service):**
  - `WORKFLOW_BACKEND=render_workflows` (or `inline_async` in dev/test only)
  - When `render_workflows`: `RENDER_API_KEY`, `RENDER_WORKFLOW_SLUG`
- **Hybrid Retrieval Flag:** `BRIDGE_HYBRID_RETRIEVAL_ENABLED=true`

## 2. Database Migrations (Neon PostgreSQL)
Run `alembic upgrade head` (applies `0001` through `0005_add_source_file_blobs`).

## 3. Migrating Existing Local Uploads to PostgreSQL
1. Dry-run first: `python scripts/migrate_local_files_to_postgres.py`
2. Apply after reviewing report: `python scripts/migrate_local_files_to_postgres.py --apply`
(Never deletes local files automatically.)

## 4. Render Workflows Service (Blueprint `type: workflow`)
1. `render.yaml` defines `bridge-workflows` (`type: workflow`, `runtime: python`, `region: oregon`, `buildCommand: pip install -r requirements.txt`, `startCommand: PYTHONPATH=backend python -m app.workflows.render_app`).
2. Set `DATABASE_URL`, `GEMINI_API_KEY`, `BRIDGE_AI_ENCRYPTION_MASTER_KEY`, and `BRIDGE_FILE_STORAGE_BACKEND=postgres` on `bridge-workflows`, and set `WORKFLOW_BACKEND=render_workflows`, `RENDER_API_KEY`, and `RENDER_WORKFLOW_SLUG=bridge-workflows` on `bridge-backend`.
3. Workflows retrieve original files directly from Neon `source_file_blobs` (`BYTEA`) by `source_id` with SHA-256 and `content_version` verification.
