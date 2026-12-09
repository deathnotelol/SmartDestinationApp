"""Safely remove the two confirmed legacy/manual destination rows.

Run from the repository root:
    python scripts/cleanup_manual_destinations.py

The script creates a timestamped SQLite backup before deleting anything. It only
removes rows with IDs 1 and 2 when their names match the audited legacy records
and source_destination_id is NULL. CSV-imported destinations are not modified.
"""
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "travel_project.db"

EXPECTED_ROWS = {
    1: "Bagan",
    2: "အင်းလေးကန်",
}


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = DB_PATH.with_name(f"{DB_PATH.name}.backup_{timestamp}")

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, name, source_destination_id
            FROM destinations
            WHERE id IN (1, 2)
            ORDER BY id
            """
        ).fetchall()

        actual = {row["id"]: row["name"] for row in rows}
        if len(rows) != 2 or actual != EXPECTED_ROWS:
            raise RuntimeError(
                "Safety check failed. Expected exactly ID 1 = Bagan and "
                "ID 2 = အင်းလေးကန်. No records were deleted. "
                f"Found: {actual!r}"
            )

        if any(row["source_destination_id"] is not None for row in rows):
            raise RuntimeError(
                "Safety check failed: one of the target rows has a source ID. "
                "No records were deleted."
            )

        # Use SQLite's backup API for a consistent backup of the live database.
        with sqlite3.connect(backup_path) as backup_conn:
            conn.backup(backup_conn)

        conn.execute("BEGIN IMMEDIATE")
        for row_id, expected_name in EXPECTED_ROWS.items():
            cursor = conn.execute(
                """
                DELETE FROM destinations
                WHERE id = ?
                  AND name = ?
                  AND source_destination_id IS NULL
                """,
                (row_id, expected_name),
            )
            if cursor.rowcount != 1:
                raise RuntimeError(
                    f"Expected to delete exactly one matching row for ID {row_id}; "
                    f"deleted {cursor.rowcount}."
                )

        remaining = conn.execute(
            "SELECT COUNT(*) FROM destinations WHERE id IN (1, 2)"
        ).fetchone()[0]
        if remaining != 0:
            raise RuntimeError(
                f"Post-delete verification failed: {remaining} target rows remain."
            )

        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM destinations").fetchone()[0]

        print("Cleanup completed successfully.")
        print(f"Deleted legacy rows: {sorted(EXPECTED_ROWS)}")
        print(f"Remaining database destinations: {total}")
        print(f"Backup created: {backup_path.relative_to(ROOT)}")
        print("CSV-imported rows were not modified.")

    except Exception:
        if conn.in_transaction:
            conn.rollback()
        if backup_path.exists():
            print(f"Database backup retained at: {backup_path.relative_to(ROOT)}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
