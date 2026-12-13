"""Non-destructive migration utility: import local_storage files into PostgreSQL source_file_blobs.

Defaults to --dry-run. Pass --apply to persist blobs into PostgreSQL.
Never deletes local files or source metadata, and never overwrites a different content version.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import sys
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings
from app.db.models import SourceFileBlob, SourceRecord
from app.db.session import DatabaseManager


async def migrate(*, apply: bool, local_dir: Path) -> int:
    settings = get_settings()
    if not settings.database_url:
        print("ERROR: DATABASE_URL is not configured.")
        return 2

    db = DatabaseManager(settings)
    migrated = 0
    skipped_existing = 0
    missing_local = 0
    mismatched = 0

    try:
        async with db.session_factory() as session:
            records = list((await session.execute(select(SourceRecord))).scalars().all())
            for rec in records:
                existing = (
                    await session.execute(
                        select(SourceFileBlob.id, SourceFileBlob.sha256, SourceFileBlob.content_version).where(
                            SourceFileBlob.source_id == rec.id
                        )
                    )
                ).first()
                if existing is not None:
                    skipped_existing += 1
                    continue

                candidate = local_dir / rec.storage_reference
                if not candidate.is_file():
                    missing_local += 1
                    print(f"[MISSING] source_id={rec.id} file={rec.original_filename}")
                    continue

                data = candidate.read_bytes()
                sha = hashlib.sha256(data).hexdigest()
                if sha != rec.checksum or len(data) != rec.file_size:
                    mismatched += 1
                    print(f"[MISMATCH] source_id={rec.id} expected_sha={rec.checksum} actual_sha={sha}")
                    continue

                version = int((rec.metadata_json or {}).get("document_version") or 1)
                if apply:
                    blob = SourceFileBlob(
                        source_id=rec.id,
                        user_id=rec.user_id,
                        content=data,
                        mime_type=rec.media_type,
                        size_bytes=len(data),
                        sha256=sha,
                        content_version=version,
                    )
                    session.add(blob)
                    await session.flush()
                    migrated += 1
                    print(f"[MIGRATED] source_id={rec.id} bytes={len(data)}")
                else:
                    migrated += 1
                    print(f"[DRY-RUN] would migrate source_id={rec.id} bytes={len(data)}")

            if apply:
                await session.commit()
    finally:
        await db.dispose()

    print(
        f"Summary: mode={'APPLY' if apply else 'DRY-RUN'} "
        f"migrated={migrated} skipped_existing={skipped_existing} "
        f"missing_local={missing_local} mismatched={mismatched}"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate local_storage files to PostgreSQL BYTEA.")
    parser.add_argument("--apply", action="store_true", help="Actually write blobs to PostgreSQL (default is dry-run).")
    parser.add_argument("--local-dir", type=Path, default=Path("local_storage"), help="Local storage root directory.")
    args = parser.parse_args()
    return asyncio.run(migrate(apply=args.apply, local_dir=args.local_dir))


if __name__ == "__main__":
    raise SystemExit(main())
