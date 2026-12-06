
"""Import destination Myanmar aliases from the CSV mapping file."""

import csv
import sqlite3

from src.database import DB_PATH, get_connection
from src.language_mapping import normalize_text, init_language_tables

CSV_PATH = "data/destination_language_mapping_template.csv"

def import_destination_language_mapping(db_path=DB_PATH):
    init_language_tables(db_path)

    conn = get_connection(db_path)

    stats = {
        "csv_rows": 0,
        "destinations_matched": 0,
        "aliases_inserted": 0,
        "aliases_existing_or_conflicting": 0,
        "destinations_not_matched": 0,
        "source_id_mismatches": 0,
    }

    try:
        with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)

            for row in reader:
                stats["csv_rows"] += 1

                db_id = (row.get("destination_db_id") or "").strip()
                source_id = (row.get("source_destination_id") or "").strip()
                english_name = (row.get("english_name") or "").strip()

                if not db_id or not english_name:
                    stats["destinations_not_matched"] += 1
                    continue

                destination = conn.execute(
                    "SELECT id, name, destination_name, source_destination_id "
                    "FROM destinations WHERE id = ?",
                    (int(db_id),),
                ).fetchone()

                if not destination:
                    stats["destinations_not_matched"] += 1
                    continue

                # Ensure the CSV source ID belongs to the same DB record.
                actual_source_id = (
                    destination["source_destination_id"] or ""
                ).strip()

                if source_id and actual_source_id != source_id:
                    stats["source_id_mismatches"] += 1
                    continue

                actual_name = (
                    destination["destination_name"]
                    or destination["name"]
                    or ""
                ).strip()

                # Avoid linking a CSV row to the wrong destination.
                original_name = (row.get("original_name") or "").strip()

                if normalize_text(actual_name) != normalize_text(english_name):
                    is_legacy_inle = (
                        int(db_id) == 2
                        and normalize_text(actual_name) == normalize_text("အင်းလေးကန်")
                        and normalize_text(english_name) == normalize_text("Inle Lake")
                        and normalize_text(original_name) == normalize_text("အင်းလေးကန်")
                    )

                    if not is_legacy_inle:
                        stats["destinations_not_matched"] += 1
                        continue

                stats["destinations_matched"] += 1

                aliases = [
                    (row.get("myanmar_name") or "").strip()
                ]

                other_aliases = (
                    row.get("other_myanmar_aliases") or ""
                ).strip()

                # Current CSV uses | or ; to separate additional aliases.
                for separator in ("|", ";"):
                    other_aliases = other_aliases.replace(separator, ",")

                aliases.extend(
                    item.strip()
                    for item in other_aliases.split(",")
                    if item.strip()
                )

                # Remove duplicate aliases within this CSV row.
                unique_aliases = {}
                for alias in aliases:
                    if alias:
                        unique_aliases[normalize_text(alias)] = alias

                for alias in unique_aliases.values():
                    cursor = conn.execute(
                        """
                        INSERT OR IGNORE INTO destination_aliases (
                            source_destination_id,
                            destination_db_id,
                            language_code,
                            alias,
                            normalized_alias
                        )
                        VALUES (?, ?, 'my', ?, ?)
                        """,
                        (
                            actual_source_id,
                            int(db_id),
                            alias,
                            normalize_text(alias),
                        ),
                    )

                    if cursor.rowcount:
                        stats["aliases_inserted"] += 1
                    else:
                        stats["aliases_existing_or_conflicting"] += 1

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

    return stats

if __name__ == "__main__":
    result = import_destination_language_mapping()

    print("=" * 48)
    print("DESTINATION LANGUAGE MAPPING IMPORT")
    print("=" * 48)

    for key, value in result.items():
        print(f"{key}: {value}")

    print("=" * 48)