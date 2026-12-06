"""Audit and safely remove out-of-scope Company Lens MongoDB records.

Default mode is read-only. Apply mode first writes a complete compressed BSON-JSON
backup of every collection to a local directory, then deletes only records that
have an explicit company identifier outside the frozen 57-company cohort.

Records without a recognized company identifier are preserved and reported.
This intentionally avoids deleting shared/project-level records by guesswork.

Run:
    python -m scripts.audit_and_cleanup_out_of_scope
    python -m scripts.audit_and_cleanup_out_of_scope --apply --backup-dir backups/pre_scope_cleanup

The backup directory must be outside the repository and have sufficient disk space.
"""

from __future__ import annotations

import argparse
import gzip
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bson import json_util

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_COMPANY_SYMBOLS


IDENTIFIER_FIELDS = ("company_symbol", "symbol", "ticker", "companySymbol")


def _company_identifier(document: dict[str, Any]) -> tuple[str | None, bool]:
    values = []
    for field in IDENTIFIER_FIELDS:
        value = document.get(field)
        if isinstance(value, str) and value.strip():
            values.append(value.strip().upper())
    if not values:
        return None, False
    # Conflicting identifiers are ambiguous: preserve the record.
    unique = set(values)
    if len(unique) != 1:
        return None, True
    return values[0], False


def _collection_audit(collection, protected: set[str]) -> dict[str, Any]:
    counts = {
        "total": collection.count_documents({}),
        "in_scope": 0,
        "out_of_scope": 0,
        "unscoped": 0,
        "ambiguous": 0,
    }
    for document in collection.find({}, {"company_symbol": 1, "symbol": 1, "ticker": 1, "companySymbol": 1}):
        identifier, ambiguous = _company_identifier(document)
        if ambiguous:
            counts["ambiguous"] += 1
        elif identifier is None:
            counts["unscoped"] += 1
        elif identifier in protected:
            counts["in_scope"] += 1
        else:
            counts["out_of_scope"] += 1
    return counts


def _backup_database(db, backup_dir: Path) -> list[Path]:
    backup_dir.mkdir(parents=True, exist_ok=False)
    outputs = []
    for name in sorted(db.list_collection_names()):
        path = backup_dir / f"{name}.jsonl.gz"
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            for document in db[name].find({}).batch_size(500):
                handle.write(json_util.dumps(document, ensure_ascii=False))
                handle.write("\n")
        outputs.append(path)
    manifest = {
        "database": db.name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "collections": [path.name for path in outputs],
        "format": "MongoDB Extended JSON Lines compressed with gzip",
    }
    (backup_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return outputs


def _delete_out_of_scope(db, protected: set[str]) -> dict[str, int]:
    deleted = {}
    for name in sorted(db.list_collection_names()):
        collection = db[name]
        if name == "companies":
            result = collection.delete_many({"symbol": {"$exists": True, "$type": "string", "$nin": sorted(protected)}})
            deleted[name] = result.deleted_count
            continue

        # Only remove records with a clear, explicit out-of-scope identifier.
        # Ambiguous and unscoped records remain untouched.
        query = {
            "$or": [
                {field: {"$exists": True, "$type": "string", "$nin": sorted(protected)}}
                for field in IDENTIFIER_FIELDS
            ]
        }
        # Delete one record only when all populated identifier fields agree
        # on a single out-of-scope symbol. Conflicting records are retained.
        ids_to_delete = []
        projection = {field: 1 for field in IDENTIFIER_FIELDS}
        for document in collection.find(query, projection).batch_size(500):
            identifier, ambiguous = _company_identifier(document)
            if identifier is not None and not ambiguous and identifier not in protected:
                ids_to_delete.append(document["_id"])
        if ids_to_delete:
            result = collection.delete_many({"_id": {"$in": ids_to_delete}})
            deleted[name] = result.deleted_count
        else:
            deleted[name] = 0
    return deleted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Back up all collections, then delete out-of-scope records.")
    parser.add_argument("--backup-dir", type=Path, help="New local directory for the pre-deletion backup (required with --apply).")
    args = parser.parse_args()

    if args.apply and not args.backup_dir:
        parser.error("--backup-dir is required with --apply")
    if args.backup_dir and args.backup_dir.exists():
        parser.error(f"Backup directory already exists: {args.backup_dir}")

    client = None
    try:
        client, db = connect_to_mongodb()
        protected = set(PROJECT_COMPANY_SYMBOLS)
        if len(protected) != 57:
            raise RuntimeError(f"Frozen cohort must contain exactly 57 unique symbols; found {len(protected)}")

        registry_symbols = {
            (item.get("symbol") or "").strip().upper()
            for item in db["companies"].find({}, {"symbol": 1})
            if isinstance(item.get("symbol"), str) and item.get("symbol").strip()
        }
        missing = sorted(protected - registry_symbols)
        present = sorted(protected & registry_symbols)
        if missing:
            raise RuntimeError(
                "Cleanup stopped: protected cohort registry is incomplete. "
                f"Missing symbols: {', '.join(missing)}"
            )

        print(f"Database: {db.name}")
        print(f"Protected cohort: {len(present)}/57")
        print(f"Out-of-scope registry symbols: {len(registry_symbols - protected)}")
        print("\nCollection audit (no writes):")
        audit = {}
        for name in sorted(db.list_collection_names()):
            audit[name] = _collection_audit(db[name], protected)
            print(f"  {name}: {audit[name]}")

        if not args.apply:
            print("\nDRY RUN ONLY. No records were changed.")
            print("Review the audit, then rerun with --apply and a NEW backup directory to execute cleanup.")
            return 0

        print("\nCreating complete local backup before any deletion...")
        outputs = _backup_database(db, args.backup_dir)
        print(f"Backup complete: {len(outputs)} collections in {args.backup_dir}")

        deleted = _delete_out_of_scope(db, protected)
        print("\nDeleted out-of-scope records:")
        for name, count in deleted.items():
            print(f"  {name}: {count}")

        remaining_symbols = {
            (item.get("symbol") or "").strip().upper()
            for item in db["companies"].find({}, {"symbol": 1})
            if isinstance(item.get("symbol"), str) and item.get("symbol").strip()
        }
        if remaining_symbols != protected:
            raise RuntimeError(
                "Post-cleanup registry verification failed. "
                f"Missing={sorted(protected - remaining_symbols)}, "
                f"unexpected={sorted(remaining_symbols - protected)}"
            )
        print("\nPASS: companies registry contains exactly the 57 protected symbols.")
        print("Unscoped/ambiguous records were preserved. Review storage usage in Atlas after cleanup.")
        return 0
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    raise SystemExit(main())
