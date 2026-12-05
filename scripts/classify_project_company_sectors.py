"""Preview or persist broad sectors for the frozen 57-company cohort.

Safe by default: without --write this script performs read-only inspection.
Only PROJECT_COMPANY_SYMBOLS are considered. Existing non-placeholder sector
values are preserved, and the source industry field is never modified.
"""

import argparse
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_COMPANY_LIMIT, PROJECT_COMPANY_SYMBOLS, PROJECT_SCOPE_ID
from database.sector_classification import SECTOR_CLASSIFICATION_VERSION, classify_industry_sector

PLACEHOLDER_SECTORS = {"", "unknown", "none", "n/a"}


def build_classification_plan(companies):
    plan = []
    for company in companies:
        current = company.get("sector")
        current_text = str(current).strip() if current is not None else ""
        if current_text.lower() not in PLACEHOLDER_SECTORS:
            proposed, action = current_text, "preserve_existing"
        else:
            proposed = classify_industry_sector(company.get("industry"))
            action = "update" if proposed else "unclassified"
        plan.append({
            "symbol": company["symbol"],
            "industry": company.get("industry"),
            "current_sector": current,
            "proposed_sector": proposed,
            "action": action,
        })
    return plan


def run(write=False):
    client, db = connect_to_mongodb()
    try:
        expected = list(PROJECT_COMPANY_SYMBOLS)
        records = list(db.companies.find(
            {"symbol": {"$in": expected}},
            {"_id": 0, "symbol": 1, "company_name": 1, "industry": 1, "sector": 1},
        ))
        by_symbol = {item["symbol"]: item for item in records if item.get("symbol") in expected}
        missing = [symbol for symbol in expected if symbol not in by_symbol]

        print(f"Database: {db.name}")
        print(f"Project scope: {PROJECT_SCOPE_ID}")
        print(f"Expected cohort: {PROJECT_COMPANY_LIMIT}")
        print(f"Found cohort records: {len(by_symbol)}")
        print(f"Mode: {'WRITE' if write else 'READ-ONLY PREVIEW'}")
        if missing:
            print("ABORT: cohort records are missing:")
            for symbol in missing:
                print(f"  - {symbol}")
            return 1

        plan = build_classification_plan([by_symbol[symbol] for symbol in expected])
        for item in plan:
            print(
                f"{item['symbol']:<12} | {item['industry'] or 'No industry':<38} | "
                f"{item['current_sector'] or 'NULL'} -> "
                f"{item['proposed_sector'] or 'UNCLASSIFIED'} | {item['action']}"
            )

        updates = [item for item in plan if item["action"] == "update"]
        preserved = [item for item in plan if item["action"] == "preserve_existing"]
        unclassified = [item for item in plan if item["action"] == "unclassified"]
        print("\nSUMMARY")
        print(f"  Proposed updates: {len(updates)}")
        print(f"  Existing sectors preserved: {len(preserved)}")
        print(f"  Unclassified: {len(unclassified)}")

        if not write:
            print("\nNo database changes made. Re-run with --write only after")
            print("confirming MongoDB Atlas write access has been restored.")
            return 0
        if unclassified:
            print("\nABORT: at least one industry has no safe mapping.")
            print("Resolve the mapping before applying any cohort updates.")
            return 2

        modified = 0
        now = datetime.now(timezone.utc)
        for item in updates:
            result = db.companies.update_one(
                {"symbol": item["symbol"], "sector": item["current_sector"]},
                {"$set": {
                    "sector": item["proposed_sector"],
                    "sector_classification_method": "industry_keyword_mapping",
                    "sector_classification_version": SECTOR_CLASSIFICATION_VERSION,
                    "updated_at": now,
                }},
            )
            if result.matched_count != 1:
                raise RuntimeError(f"Concurrent change detected; stopped at {item['symbol']}.")
            modified += result.modified_count

        print(f"\nUpdated sector metadata for {modified} companies.")
        print("Industry labels and non-cohort company records were preserved.")
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Persist mappings after write access is restored.")
    raise SystemExit(run(write=parser.parse_args().write))
