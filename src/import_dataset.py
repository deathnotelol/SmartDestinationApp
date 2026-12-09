
from pathlib import Path
import math
import re
import csv
import sqlite3

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent

CSV_PATH = (
    BASE_DIR
    / "data"
    / "myanmar_1000_tourist_destinations_enriched.csv"
)

DB_PATH = BASE_DIR / "database" / "travel_project.db"
IMAGE_MANIFEST_PATH = BASE_DIR / "data" / "supporting" / "destination_images.csv"

# CSV column များအတွက် SQLite data types
COLUMN_TYPES = {
    "source_destination_id": "TEXT",
    "destination_name": "TEXT",
    "state_region": "TEXT",
    "town_or_area": "TEXT",
    "category": "TEXT",
    "attraction_type": "TEXT",
    "popularity_level": "TEXT",
    "budget_level": "TEXT",
    "recommended_duration": "TEXT",
    "landscape_type": "TEXT",
    "description": "TEXT",
    "best_season": "TEXT",
    "ideal_months": "TEXT",
    "travel_style_tags": "TEXT",
    "activity_tags": "TEXT",
    "estimated_cost_tier": "TEXT",
    "recommended_duration_hours": "REAL",
    "indoor_outdoor": "TEXT",
    "family_friendly_estimate": "TEXT",
    "mobility_accessibility": "TEXT",
    "transport_options": "TEXT",
    "accommodation_nearby": "TEXT",
    "food_options_nearby": "TEXT",
    "photo_opportunities": "TEXT",
    "nearby_destination_group": "TEXT",
    "latitude": "REAL",
    "longitude": "REAL",
    "entrance_fee_status": "TEXT",
    "opening_hours": "TEXT",
    "current_access_status": "TEXT",
    "safety_status": "TEXT",
    "user_rating": "REAL",
    "review_count": "INTEGER",
    "user_preference_label": "TEXT",
    "visited_label": "TEXT",
    "data_confidence": "TEXT",
    "source_note": "TEXT",
    "last_verified_date": "TEXT",
    "source_group": "TEXT",
    "experience_profile": "TEXT",
    "activity_details": "TEXT",
    "visitor_fit": "TEXT",
    "planning_guidance": "TEXT",
    "recommendation_text": "TEXT",
    "enrichment_method": "TEXT",
    "enrichment_confidence": "TEXT",
    "data_quality_note": "TEXT",
}

def clean_value(value):
    """Pandas NaN ကို SQLite NULL အဖြစ် ပြောင်းသည်။"""

    if pd.isna(value):
        return None

    if hasattr(value, "item"):
        value = value.item()

    if isinstance(value, float) and not math.isfinite(value):
        return None

    return value

def get_recommended_days(duration):
    """
    Legacy app အတွက် compatibility value သတ်မှတ်သည်။
    မူရင်း duration ကို recommended_duration နှင့်
    recommended_duration_hours ထဲမှာ သီးခြားသိမ်းထားသည်။
    """

    if not duration:
        return 1

    match = re.search(r"\d+", str(duration))

    if match:
        return max(1, int(match.group()))

    return 1

def migrate_database(conn):
    """ရှိပြီးသား destinations table ကို မဖျက်ဘဲ column တိုးချဲ့သည်။"""

    existing_columns = {
        row[1]
        for row in conn.execute(
            "PRAGMA table_info(destinations)"
        ).fetchall()
    }

    for column, data_type in COLUMN_TYPES.items():

        # destination_id ကို source_destination_id အဖြစ် သိမ်းမည်။
        if column == "source_destination_id":
            db_column = "source_destination_id"
        else:
            db_column = column

        if db_column not in existing_columns:
            conn.execute(
                f'ALTER TABLE destinations '
                f'ADD COLUMN "{db_column}" {data_type}'
            )

    # Import ထပ်လုပ်လည်း Record မပွားစေရန် Unique Index
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS
        idx_destinations_source_id
        ON destinations(source_destination_id)
        """
    )

    conn.commit()

def load_image_manifest():
    """Read selected image URLs by source destination ID."""
    if not IMAGE_MANIFEST_PATH.exists():
        return {}

    with IMAGE_MANIFEST_PATH.open("r", encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file)
        return {
            str(row.get("destination_id", "")).strip():
                str(row.get("image_path", "")).strip()
            for row in rows
            if str(row.get("destination_id", "")).strip()
            and str(row.get("image_path", "")).strip().startswith(("http://", "https://"))
        }


def import_dataset():
    print("=" * 60)
    print("SMART DESTINATION - CSV DATABASE IMPORT")
    print("=" * 60)

    if not CSV_PATH.exists():
        raise FileNotFoundError(f"CSV not found: {CSV_PATH}")

    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    df = pd.read_csv(CSV_PATH)
    image_manifest = load_image_manifest()
    print("Selected destination image URLs loaded:", len(image_manifest))

    if "destination_id" not in df.columns:
        raise ValueError("CSV is missing destination_id column.")

    if df["destination_id"].isna().any():
        raise ValueError("CSV contains empty destination IDs.")

    if df["destination_id"].duplicated().any():
        raise ValueError("CSV contains duplicate destination IDs.")

    expected_columns = set(COLUMN_TYPES) - {
        "source_destination_id"
    }

    missing_columns = expected_columns - set(df.columns)

    if missing_columns:
        raise ValueError(
            f"CSV missing required columns: {sorted(missing_columns)}"
        )

    conn = sqlite3.connect(DB_PATH)

    try:
        migrate_database(conn)

        imported_count = 0

        with conn:
            for _, row in df.iterrows():

                source_id = str(row["destination_id"]).strip()

                # CSV မူရင်း Data များ
                record = {
                    "source_destination_id": source_id
                }

                for column in expected_columns:
                    record[column] = clean_value(row[column])

                # လက်ရှိ Streamlit App နဲ့ ချိတ်ဆက်ရန်
                style_tags = str(row["travel_style_tags"] or "")
                activity_tags = str(row["activity_tags"] or "")
                attraction = str(row["attraction_type"] or "")
                landscape = str(row["landscape_type"] or "")

                combined_tags = " ".join(
                    value
                    for value in [
                        style_tags,
                        activity_tags,
                        attraction,
                        landscape,
                    ]
                    if value and value.lower() != "nan"
                )

                record.update({
                    "name": str(row["destination_name"]).strip(),
                    "region": str(row["state_region"]).strip(),
                    "category": str(row["category"]).strip(),
                    "tags": combined_tags,
                    "budget": str(row["budget_level"]).strip(),
                    "est_cost_mmk": 0,
                    "season": str(row["best_season"]).strip(),
                    "recommended_days": get_recommended_days(
                        row["recommended_duration"]
                    ),
                    "hotel_name": "",
                    "rating": (
                        clean_value(row["user_rating"])
                        if clean_value(row["user_rating"]) is not None
                        else 4.5
                    ),
                    "description": str(row["description"]).strip(),
                    "image_path": image_manifest.get(source_id, ""),
                })

                columns = list(record.keys())

                quoted_columns = ", ".join(
                    f'"{column}"' for column in columns
                )

                placeholders = ", ".join(
                    ["?"] * len(columns)
                )

                update_columns = [
                    column
                    for column in columns
                    if column != "source_destination_id"
                ]

                update_clause = ", ".join(
                    (
                        '"image_path" = CASE '
                        "WHEN COALESCE(destinations.image_path, '') = '' "
                        'THEN excluded.image_path ELSE destinations.image_path END'
                    )
                    if column == "image_path"
                    else f'"{column}" = excluded."{column}"'
                    for column in update_columns
                )

                sql = f"""
                    INSERT INTO destinations ({quoted_columns})
                    VALUES ({placeholders})
                    ON CONFLICT(source_destination_id)
                    DO UPDATE SET {update_clause}
                """

                conn.execute(
                    sql,
                    [record[column] for column in columns]
                )

                imported_count += 1

        total_count = conn.execute(
            "SELECT COUNT(*) FROM destinations"
        ).fetchone()[0]

        csv_count = conn.execute(
            """
            SELECT COUNT(*)
            FROM destinations
            WHERE source_destination_id IS NOT NULL
            """
        ).fetchone()[0]

        print("\nImport completed successfully!")
        print("CSV records processed:", imported_count)
        print("CSV destinations in database:", csv_count)
        print("Total database records:", total_count)

        print("\nSample imported destinations:")

        sample = pd.read_sql_query(
            """
            SELECT
                source_destination_id,
                name,
                region,
                category,
                budget,
                rating
            FROM destinations
            WHERE source_destination_id IS NOT NULL
            ORDER BY source_destination_id
            LIMIT 5
            """,
            conn,
        )

        print(sample.to_string(index=False))

    finally:
        conn.close()

if __name__ == "__main__":
    import_dataset()