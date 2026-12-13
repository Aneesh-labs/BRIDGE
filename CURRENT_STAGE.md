# CURRENT_STAGE.md

- **Active Stage:** BRIDGE 3.0 — PostgreSQL File Storage & Durable Workflow Integration
- **Current Task:** Replaced S3/R2/`boto3` object storage with durable Neon PostgreSQL `BYTEA` blob storage (`source_file_blobs`, Alembic `0005_add_source_file_blobs`), `PostgresBlobStorageProvider`, streaming upload size limits (`20 MiB`), per-user quotas (`100 MiB`), `/api/v1/materials/storage-usage`, SHA-256 & content-version verification in `MapReduceJobRunner`, updated `/api/v1/health/ready`, frontend error mappings, and non-destructive `scripts/migrate_local_files_to_postgres.py`.
- **Immediate Next Steps:**
  1. Push `main` to `origin` (`Aneesh-labs/aneeshbridge`) and `BRIDGE` (`Aneesh-labs/BRIDGE`), then run `alembic upgrade head` on production and redeploy Render & Vercel.
