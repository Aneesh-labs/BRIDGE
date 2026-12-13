# BRIDGE 3.0 — PostgreSQL File Storage & Background Workflow Integration Plan

## 1. Repository Audit Findings

### Existing Architecture Discovered
- **Ingestion Routes (`backend/app/api/routes/ingestion.py`)**: Currently instantiate `LocalObjectStorage(Path(settings.local_storage_dir))` directly for upload, download, and delete, with `create_storage_provider` commented out.
- **Storage Package (`backend/app/storage/`)**: Contains `base.py`, `exceptions.py`, `factory.py`, `local.py`, `models.py`, and `s3.py` (using `boto3`). Uncommitted changes in `factory.py`, `test_object_storage.py`, and `render.yaml` enforce `STORAGE_BACKEND=s3` in production.
- **Dependencies & Config**: `requirements.txt` includes `boto3>=1.35.0`; `backend/app/core/config.py` includes `storage_backend`, `s3_endpoint_url`, `s3_bucket`, `s3_region`, `s3_access_key_id`, `s3_secret_access_key`, `s3_public_base_url`.
- **Database Schema (`backend/app/db/models.py`, `backend/alembic/versions/0001..0004`)**: `source_records` stores file metadata (`id`, `user_id`, `original_filename`, `media_type`, `file_size`, `checksum`, `processing_status`, `storage_reference`, `metadata_json`, `created_at`). No `BYTEA` blob table exists yet.
- **Workflows (`backend/app/workflows/dispatcher.py`, `backend/app/workflows/render_app.py`, `backend/app/services/map_reduce_analysis.py`)**: `WorkflowDispatcher` passes only IDs (`analysis_job_id`, `source_id`, `user_id`) to Render Workflows. `MapReduceJobRunner` loads `ULRDocument` from `learning_artifacts`, without verifying or retrieving original file bytes/checksums from PostgreSQL blob storage.
- **Local Files**: No `local_storage/` directory exists in the workspace.

## 2. Target Architecture
- **Neon PostgreSQL (`source_file_blobs`)** stores original uploaded file bytes in a dedicated `BYTEA` (`LargeBinary`) column with `source_id` (unique FK to `source_records.id`), `user_id` (FK to `users.id`), `mime_type`, `size_bytes`, `sha256`, `content_version`, `created_at`, `updated_at`.
- **Zero External Object Storage**: Remove `s3.py`, `boto3`, `S3_*`, `STORAGE_BACKEND=s3`, and Cloudflare/R2 instructions.
- **Storage Provider Abstraction**:
  - `PostgresBlobStorageProvider` (`BRIDGE_FILE_STORAGE_BACKEND=postgres`, production default, fail-closed).
  - `LocalStorageProvider` (`BRIDGE_FILE_STORAGE_BACKEND=local`, development/testing only).
- **Quotas & Limits**: Configurable `BRIDGE_MAX_UPLOAD_BYTES` (default 20 MiB), `BRIDGE_MAX_USER_STORAGE_BYTES` (default 100 MiB), `BRIDGE_UPLOAD_CONCURRENCY` (default 4). Streaming/chunked upload size enforcement returning HTTP `413`.
- **Workflow Integration**: `MapReduceJobRunner` verifies `source_records` + `source_file_blobs` ownership, `sha256` integrity, and `content_version` from Neon PostgreSQL without touching any local filesystem path.

## 3. Execution Units
1. **Unit 1**: Repository audit & plan (`POSTGRESQL_FILE_STORAGE_PLAN.md`).
2. **Unit 2**: `SourceFileBlob` ORM model + Alembic migration `0005_add_source_file_blobs.py` + DB tests.
3. **Unit 3**: `SourceFileStorage` / `PostgresBlobStorageProvider` / `LocalStorageProvider` + factory.
4. **Unit 4**: Ingestion upload/download/delete + quota & streaming size limit integration + API tests.
5. **Unit 5**: Workflow & Map-Reduce PostgreSQL blob retrieval, SHA-256 & version verification.
6. **Unit 6**: Remove `s3.py`, `boto3`, `S3_*` config/runbook references + update `/health/ready`.
7. **Unit 7**: Frontend upload, download, quota/413 error handling, and analysis verification.
8. **Unit 8**: Non-destructive `scripts/migrate_local_files_to_postgres.py` + documentation + full regression.
