"""Safe, dry-run-by-default migration utility from local_storage/ to S3-compatible object storage."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.models import SourceRecord  # noqa: E402
from app.db.session import DatabaseManager  # noqa: E402
from app.storage import LocalStorageProvider, create_storage_provider, compute_sha256  # noqa: E402


async def migrate(*, apply: bool = False) -> dict[str, object]:
    settings = get_settings()
    local_store = LocalStorageProvider(settings.local_storage_dir)
    target_store = create_storage_provider(settings) if apply else None

    db = DatabaseManager(settings)
    report: dict[str, object] = {
        "dry_run": not apply,
        "scanned": 0,
        "migrated": 0,
        "already_present": 0,
        "missing_local": 0,
        "checksum_mismatch": 0,
        "items": [],
    }
    items: list[dict[str, object]] = []

    try:
        async with db.session_factory() as session:
            rows = (await session.execute(select(SourceRecord))).scalars().all()
            for rec in rows:
                report["scanned"] = int(report["scanned"]) + 1
                key = rec.storage_reference
                if not await local_store.exists(key=key):
                    report["missing_local"] = int(report["missing_local"]) + 1
                    items.append({"source_id": str(rec.id), "key": key, "status": "missing_local"})
                    continue

                data = await local_store.get_object(key=key)
                sha = compute_sha256(data)
                if rec.checksum and sha != rec.checksum:
                    report["checksum_mismatch"] = int(report["checksum_mismatch"]) + 1
                    items.append({"source_id": str(rec.id), "key": key, "status": "checksum_mismatch"})
                    continue

                if not apply or target_store is None:
                    items.append({"source_id": str(rec.id), "key": key, "status": "ready_to_migrate", "bytes": len(data)})
                    continue

                if await target_store.exists(key=key):
                    report["already_present"] = int(report["already_present"]) + 1
                    items.append({"source_id": str(rec.id), "key": key, "status": "already_present"})
                    continue

                await target_store.put_object(key=key, data=data, content_type=rec.media_type)
                head = await target_store.head_object(key=key)
                if head.size_bytes != len(data):
                    items.append({"source_id": str(rec.id), "key": key, "status": "verification_failed"})
                    continue

                meta = dict(rec.metadata_json or {})
                meta["storage_provider"] = target_store.provider_name
                meta["migrated_from"] = "local_fs"
                rec.metadata_json = meta
                report["migrated"] = int(report["migrated"]) + 1
                items.append({"source_id": str(rec.id), "key": key, "status": "migrated", "bytes": len(data)})

            if apply:
                await session.commit()
    finally:
        await db.dispose()

    report["items"] = items
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate BRIDGE local_storage uploads to S3-compatible storage.")
    parser.add_argument("--apply", action="store_true", help="Actually upload objects and update DB (default is dry-run).")
    args = parser.parse_args()
    result = asyncio.run(migrate(apply=args.apply))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
