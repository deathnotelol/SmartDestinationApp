"""Read-only audit of SQLite destination records against the enriched CSV.

Run from the repository root:
    python scripts/audit_database.py

This script opens SQLite in read-only mode. It does not call init_db(), import data,
update costs, delete records, or modify the database.
"""
import csv
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "travel_project.db"
CSV_PATH = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"CSV not found: {CSV_PATH}")

    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        csv_rows = list(reader)

    csv_ids = {
        (row.get("destination_id") or "").strip()
        for row in csv_rows
        if (row.get("destination_id") or "").strip()
    }

    # SQLite URI mode=ro ensures this audit cannot write to the DB.
    db_uri = f"file:{DB_PATH.as_posix()}?mode=ro"
    with sqlite3.connect(db_uri, uri=True) as conn:
        conn.row_factory = sqlite3.Row
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(destinations)")
        }
        if not columns:
            raise RuntimeError("The destinations table does not exist.")

        selected = [
            name for name in (
                "id", "source_destination_id", "name", "region", "category",
                "budget", "recommended_days", "rating", "description",
                "latitude", "longitude", "town_or_area", "state_region",
                "destination_name", "source_group",
            )
            if name in columns
        ]
        query = "SELECT " + ", ".join(f'"{name}"' for name in selected)
        query += " FROM destinations ORDER BY id"
        db_rows = [dict(row) for row in conn.execute(query).fetchall()]

    db_source_ids = {
        str(row.get("source_destination_id") or "").strip()
        for row in db_rows
        if str(row.get("source_destination_id") or "").strip()
    }
    manual_rows = [
        row for row in db_rows
        if row.get("id") in (1, 2)
    ]
    db_only = [
        row for row in db_rows
        if not str(row.get("source_destination_id") or "").strip()
        or str(row.get("source_destination_id") or "").strip() not in csv_ids
    ]
    csv_not_in_db = sorted(csv_ids - db_source_ids)

    result = {
        "database_path": str(DB_PATH.relative_to(ROOT)),
        "csv_path": str(CSV_PATH.relative_to(ROOT)),
        "csv_record_count": len(csv_rows),
        "csv_unique_destination_ids": len(csv_ids),
        "database_record_count": len(db_rows),
        "database_records_with_source_id": len(db_source_ids),
        "database_records_without_source_id_or_not_in_csv": len(db_only),
        "csv_ids_missing_from_database_count": len(csv_not_in_db),
        "manual_database_ids_1_and_2": manual_rows,
        "database_only_records": db_only,
        "csv_ids_missing_from_database": csv_not_in_db,
        "database_columns": sorted(columns),
        "read_only": True,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
