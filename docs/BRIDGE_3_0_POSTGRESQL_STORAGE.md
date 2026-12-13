# BRIDGE 3.0 — PostgreSQL File Storage Architecture

## 1. Why PostgreSQL BYTEA Storage
BRIDGE stores original uploaded student materials directly in Neon PostgreSQL (`source_file_blobs`) instead of external S3/R2 buckets or ephemeral Render container disks. Both the FastAPI web service and Render Workflows connect to the same Neon database, ensuring durable, transactional file persistence without external bucket credentials.

> **Capacity Note:** PostgreSQL `BYTEA` storage is designed for BRIDGE's controlled scale (default 20 MiB per file, 100 MiB per user). If the platform grows to multi-terabyte media storage, the `SourceFileStorage` abstraction (`backend/app/storage/postgres.py`) can be swapped for dedicated object storage without changing ingestion or learning engines.

## 2. Database Schema (`source_file_blobs`)
- `id` (`UUID`, PK)
- `source_id` (`UUID`, unique FK -> `source_records.id` `ON DELETE CASCADE`)
- `user_id` (`UUID`, FK -> `users.id` `ON DELETE CASCADE`)
- `content` (`BYTEA`, `deferred=True` in SQLAlchemy so listing queries never load binaries)
- `mime_type` (`VARCHAR(128)`)
- `size_bytes` (`BIGINT`)
- `sha256` (`VARCHAR(64)`)
- `content_version` (`INTEGER`)
- `created_at`, `updated_at` (`TIMESTAMPTZ`)

## 3. Upload, Download, and Workflow Lifecycle
- **Upload (`POST /api/v1/materials/upload`)**: Reads upload in 64 KiB chunks while enforcing `BRIDGE_MAX_UPLOAD_BYTES` (default 20 MiB -> HTTP `413`), validates magic-byte signatures (PDF, DOCX, TXT, MD, PNG, JPEG, WEBP), checks `BRIDGE_MAX_USER_STORAGE_BYTES` (default 100 MiB -> HTTP `413`), and atomically persists `SourceRecord` + `SourceFileBlob` + `ULRDocument` in one database transaction.
- **Download (`GET /api/v1/materials/{source_id}/download`)**: Enforces ownership (`user_id`), retrieves `SourceFileBlob.content`, verifies SHA-256 integrity, and returns the original bytes with sanitized `Content-Disposition`.
- **Workflows (`MapReduceJobRunner`)**: Receives only compact identifiers (`analysis_job_id`, `source_id`, `user_id`, `content_hash`) and verifies/retrieves `SourceFileBlob` from Neon PostgreSQL with SHA-256 and `content_version` checks before running Map–Reduce.

## 4. Configuration
- `BRIDGE_FILE_STORAGE_BACKEND=postgres` (required in production; fails closed)
- `BRIDGE_MAX_UPLOAD_BYTES=20971520`
- `BRIDGE_MAX_USER_STORAGE_BYTES=104857600`
- `BRIDGE_UPLOAD_CONCURRENCY=4`
- `BRIDGE_DOWNLOAD_CONCURRENCY=8`

## 5. Data Migration
Use `python scripts/migrate_local_files_to_postgres.py` (dry-run by default; `--apply` to write) if any historical files exist in `local_storage/`. Local files are never deleted automatically.
