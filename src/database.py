
import json
import os
import sqlite3
from typing import Any, Dict, List, Optional

import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Committed seed database shipped with the repository (read-only source).
SEED_DB_PATH = os.path.join(BASE_DIR, "database", "travel_project.db")
# Live database. Set DB_PATH (for example /data/travel_project.db on a Railway
# Volume) to keep the database outside the ephemeral deploy filesystem.
DB_PATH = os.path.abspath(os.environ.get("DB_PATH", "").strip() or SEED_DB_PATH)
# Persistent uploads can live outside the Git checkout on self-hosted servers.
IMAGES_DIR = os.path.abspath(
    os.environ.get("SMARTDESTINATION_IMAGE_DIR", "").strip()
    or os.path.join(BASE_DIR, "data", "images")
)
CSV_PATH = os.path.join(
    BASE_DIR,
    "data",
    "myanmar_1000_tourist_destinations_enriched.csv",
)
# Production image metadata is persistent state, not release code. Deployments
# may point this at /var/lib/smartdestinationapp/state/destination_images.csv.
IMAGE_MANIFEST_PATH = os.path.abspath(
    os.environ.get("SMARTDESTINATION_IMAGE_MANIFEST", "").strip()
    or os.path.join(BASE_DIR, "data", "supporting", "destination_images.csv")
)

# CSV dataset columns and their SQLite types.
CSV_COLUMN_TYPES = {
    "destination_id": "TEXT",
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

COST_COLUMN_TYPES = {
    "estimated_accommodation_per_night_mmk": "INTEGER",
    "estimated_food_per_day_mmk": "INTEGER",
    "estimated_entrance_fee_mmk": "INTEGER",
    "estimated_local_transport_per_day_mmk": "INTEGER",
    "estimated_other_per_day_mmk": "INTEGER",
    "cost_estimate_basis": "TEXT",
}

LEGACY_COLUMN_TYPES = {
    "name": "TEXT NOT NULL DEFAULT ''",
    "region": "TEXT NOT NULL DEFAULT 'Myanmar'",
    "category": "TEXT NOT NULL DEFAULT 'Nature'",
    "tags": "TEXT NOT NULL DEFAULT ''",
    "budget": "TEXT NOT NULL DEFAULT 'Medium'",
    "est_cost_mmk": "INTEGER NOT NULL DEFAULT 75000",
    "season": "TEXT NOT NULL DEFAULT 'All'",
    "recommended_days": "INTEGER NOT NULL DEFAULT 2",
    "hotel_name": "TEXT NOT NULL DEFAULT ''",
    "rating": "REAL NOT NULL DEFAULT 4.5",
    "description": "TEXT NOT NULL DEFAULT ''",
    "image_path": "TEXT NOT NULL DEFAULT ''",
}

def parse_image_list(raw_val: Any) -> List[str]:
    """JSON list, comma-separated string သို့မဟုတ် single path ကို list ပြောင်းသည်။"""
    if raw_val is None:
        return []

    if isinstance(raw_val, list):
        return [str(x).strip() for x in raw_val if str(x).strip()]

    value = str(raw_val).strip()

    if not value:
        return []

    if value.startswith("["):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [
                    str(x).strip()
                    for x in parsed
                    if str(x).strip()
                ]
        except json.JSONDecodeError:
            pass

    if "," in value:
        return [
            part.strip()
            for part in value.split(",")
            if part.strip()
        ]

    return [value]

def serialize_image_list(images: List[str]) -> str:
    """Image list ကို JSON string အဖြစ် သိမ်းသည်။"""
    cleaned = []

    for item in images:
        path = str(item).strip().replace("\\", "/")

        if path and path not in cleaned:
            cleaned.append(path)

    return json.dumps(cleaned, ensure_ascii=False)

def ensure_database(db_path: str = DB_PATH, seed_path: str = SEED_DB_PATH) -> str:
    """Make sure the live database file exists, without ever overwriting it.

    Returns "existing" (file already there, untouched), "seeded" (created from
    the committed seed) or "missing" (no file and no seed to copy).
    """
    if os.path.exists(db_path):
        return "existing"
    if os.path.abspath(db_path) == os.path.abspath(seed_path) or not os.path.exists(seed_path):
        return "missing"

    directory = os.path.dirname(os.path.abspath(db_path))
    os.makedirs(directory, exist_ok=True)
    tmp_path = os.path.join(directory, f".seed-{os.getpid()}-{os.path.basename(db_path)}.tmp")
    source = sqlite3.connect(f"file:{seed_path}?mode=ro", uri=True)
    try:
        target = sqlite3.connect(tmp_path)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    try:
        # os.link fails if db_path appeared meanwhile, so a concurrent worker's
        # database is never replaced.
        os.link(tmp_path, db_path)
        result = "seeded"
    except FileExistsError:
        result = "existing"
    except OSError:
        if os.path.exists(db_path):
            result = "existing"
        else:
            os.rename(tmp_path, db_path)
            tmp_path = ""
            result = "seeded"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)
    return result


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    if db_path == DB_PATH:
        ensure_database(db_path)

    conn = sqlite3.connect(
        db_path,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row

    return conn

def _get_existing_columns(conn: sqlite3.Connection) -> set:
    rows = conn.execute(
        "PRAGMA table_info(destinations)"
    ).fetchall()

    return {row["name"] for row in rows}

def _seed_destination_cost_estimates(conn: sqlite3.Connection) -> None:
    """
    Fill missing illustrative cost estimates for imported destinations.
    These are demo estimates, not verified market prices.
    """
    rows = conn.execute(
        """
        SELECT id, budget, budget_level, category, entrance_fee_status,
               estimated_accommodation_per_night_mmk,
               estimated_food_per_day_mmk,
               estimated_entrance_fee_mmk,
               estimated_local_transport_per_day_mmk,
               estimated_other_per_day_mmk
        FROM destinations
        """
    ).fetchall()

    # Minimum illustrative lodging estimate is 50,000 MMK per night everywhere.
    # Tier differences remain so higher-cost destinations can still cost more.
    tier_values = {
        "low": (50000, 12000, 10000, 7000),
        "medium": (65000, 20000, 15000, 10000),
        "high": (90000, 30000, 20000, 15000),
    }

    for row in rows:
        tier = str(row["budget"] or row["budget_level"] or "Medium").strip().lower()
        accommodation, food, local_transport, other = tier_values.get(
            tier, tier_values["medium"]
        )

        category = str(row["category"] or "").lower()
        if any(word in category for word in ("beach", "nature", "adventure")):
            accommodation += 5000

        entrance_text = str(row["entrance_fee_status"] or "").lower()
        if "foreign visitor" in entrance_text:
            entrance = 15000 if tier == "low" else 25000
        elif any(word in entrance_text for word in ("free", "no admission", "donation")):
            entrance = 0
        else:
            entrance = {"low": 5000, "medium": 10000, "high": 15000}.get(tier, 10000)

        # Refresh the previous demo estimates as well as filling missing values.
        # Existing non-lodging values are retained when already populated.
        accommodation = max(
            50000,
            int(row["estimated_accommodation_per_night_mmk"] or 0),
            accommodation,
        )
        food = int(row["estimated_food_per_day_mmk"] or food)
        entrance = int(row["estimated_entrance_fee_mmk"] if row["estimated_entrance_fee_mmk"] is not None else entrance)
        local_transport = int(row["estimated_local_transport_per_day_mmk"] or local_transport)
        other = int(row["estimated_other_per_day_mmk"] or other)

        conn.execute(
            """
            UPDATE destinations
            SET estimated_accommodation_per_night_mmk = ?,
                estimated_food_per_day_mmk = ?,
                estimated_entrance_fee_mmk = ?,
                estimated_local_transport_per_day_mmk = ?,
                estimated_other_per_day_mmk = ?,
                cost_estimate_basis =
                    'Illustrative demo estimate with 50,000 MMK lodging floor; not a verified market price'
            WHERE id = ?
            """,
            (accommodation, food, entrance, local_transport, other, row["id"]),
        )


def init_db(db_path: str = DB_PATH) -> None:
    """
    Existing database ကို မဖျက်ဘဲ schema ကို တိုးချဲ့သည်။
    CSV data ကို ဒီ function က import မလုပ်ပါ။
    """
    conn = get_connection(db_path)

    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS destinations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL DEFAULT '',
                region TEXT NOT NULL DEFAULT 'Myanmar',
                category TEXT NOT NULL DEFAULT 'Nature',
                tags TEXT NOT NULL DEFAULT '',
                budget TEXT NOT NULL DEFAULT 'Medium',
                est_cost_mmk INTEGER NOT NULL DEFAULT 75000,
                season TEXT NOT NULL DEFAULT 'All',
                recommended_days INTEGER NOT NULL DEFAULT 2,
                hotel_name TEXT NOT NULL DEFAULT '',
                rating REAL NOT NULL DEFAULT 4.5,
                description TEXT NOT NULL DEFAULT '',
                image_path TEXT NOT NULL DEFAULT ''
            )
            """
        )

        existing_columns = _get_existing_columns(conn)

        # Add legacy columns if any are missing.
        for column, column_type in LEGACY_COLUMN_TYPES.items():
            if column not in existing_columns:
                conn.execute(
                    f'ALTER TABLE destinations ADD COLUMN "{column}" {column_type}'
                )

        existing_columns = _get_existing_columns(conn)

        # Link imported CSV records to their original dataset IDs.
        if "source_destination_id" not in existing_columns:
            conn.execute(
                """
                ALTER TABLE destinations
                ADD COLUMN source_destination_id TEXT
                """
            )

        existing_columns = _get_existing_columns(conn)

        # Add destination-level illustrative cost fields.
        for column, column_type in COST_COLUMN_TYPES.items():
            if column not in existing_columns:
                conn.execute(
                    f'ALTER TABLE destinations ADD COLUMN "{column}" {column_type}'
                )

        existing_columns = _get_existing_columns(conn)

        # Add missing enriched dataset fields.
        for column, column_type in CSV_COLUMN_TYPES.items():
            if column not in existing_columns:
                conn.execute(
                    f'ALTER TABLE destinations ADD COLUMN "{column}" {column_type}'
                )

        # Only imported records have a source_destination_id.
        # This index prevents duplicate source IDs in future inserts.
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_destinations_source_id_unique
            ON destinations(source_destination_id)
            WHERE source_destination_id IS NOT NULL
            """
        )

        _seed_destination_cost_estimates(conn)
        conn.commit()

    finally:
        conn.close()


def get_destination_cost_coverage(db_path: str = DB_PATH) -> Dict[str, Any]:
    """Return the number of destination rows with complete illustrative cost fields."""
    init_db(db_path)
    columns = list(COST_COLUMN_TYPES.keys())
    conn = get_connection(db_path)
    try:
        total = conn.execute("SELECT COUNT(*) FROM destinations").fetchone()[0]
        counts = {}
        for column in columns:
            if column == "cost_estimate_basis":
                continue
            counts[column] = conn.execute(
                f'SELECT COUNT(*) FROM destinations WHERE "{column}" IS NOT NULL'
            ).fetchone()[0]
        complete = conn.execute(
            """
            SELECT COUNT(*) FROM destinations
            WHERE estimated_accommodation_per_night_mmk IS NOT NULL
              AND estimated_food_per_day_mmk IS NOT NULL
              AND estimated_entrance_fee_mmk IS NOT NULL
              AND estimated_local_transport_per_day_mmk IS NOT NULL
              AND estimated_other_per_day_mmk IS NOT NULL
            """
        ).fetchone()[0]
        return {"total_destinations": total, "complete_destinations": complete,
                "missing_destinations": total - complete, "field_counts": counts}
    finally:
        conn.close()


def get_travel_data_coverage(db_path: str = DB_PATH) -> Dict[str, Any]:
    """Report completeness of fields used by travel-feasibility planning."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        total = conn.execute("SELECT COUNT(*) FROM destinations").fetchone()[0]
        checks = {
            "valid_coordinate_pair": """
                latitude BETWEEN 9 AND 29 AND longitude BETWEEN 92 AND 102
            """,
            "visit_duration": "recommended_duration_hours > 0",
            "transport_options": "transport_options IS NOT NULL AND TRIM(transport_options) != ''",
            "mobility_accessibility": "mobility_accessibility IS NOT NULL AND TRIM(mobility_accessibility) != ''",
            "nearby_destination_group": "nearby_destination_group IS NOT NULL AND TRIM(nearby_destination_group) != ''",
        }
        counts = {}
        for key, condition in checks.items():
            counts[key] = conn.execute(
                f"SELECT COUNT(*) FROM destinations WHERE {condition}"
            ).fetchone()[0]
        return {
            "total_destinations": total,
            "field_counts": counts,
            "coordinate_missing_or_outside_myanmar": total - counts["valid_coordinate_pair"],
            "visit_duration_missing": total - counts["visit_duration"],
        }
    finally:
        conn.close()


def _normalize_images_field(data: Dict[str, Any]) -> str:
    if isinstance(data.get("images"), list):
        return serialize_image_list(data["images"])

    return serialize_image_list(
        parse_image_list(data.get("image_path", ""))
    )


def _clean_text(value: Any) -> str:
    """Trim a user-supplied value and treat common placeholder strings as empty."""
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null"} else text


# The admin form writes the legacy columns, while search/catalogue views read the
# enriched CSV columns. Keep the paired fields in sync so a newly created or
# edited destination behaves like an imported one.
_FIELD_PAIRS = (
    ("name", "destination_name"),
    ("region", "state_region"),
    ("town_or_area", "township"),
    ("category", "attraction_type"),
    ("budget", "budget_level"),
    ("season", "best_season"),
)


def _normalize_destination_values(data: Dict[str, Any]) -> Dict[str, Any]:
    payload = dict(data)
    for primary, secondary in _FIELD_PAIRS:
        primary_value = payload.get(primary)
        secondary_value = payload.get(secondary)
        if not _clean_text(primary_value) and _clean_text(secondary_value):
            payload[primary] = secondary_value
        if not _clean_text(secondary_value) and _clean_text(primary_value):
            payload[secondary] = primary_value
    payload.pop("township", None)

    if "image_path" in payload or "images" in payload:
        image_value = payload["image_path"] if "image_path" in payload else payload.get("images")
        if isinstance(payload.get("images"), list) and "image_path" not in payload:
            payload["image_path"] = serialize_image_list(payload["images"])
        elif isinstance(image_value, list):
            payload["image_path"] = serialize_image_list(image_value)
        else:
            payload["image_path"] = serialize_image_list(parse_image_list(image_value))
    payload.pop("images", None)
    return payload


def _destination_name_exists(
    conn: sqlite3.Connection,
    name: str,
    exclude_id: Optional[int] = None,
) -> bool:
    cleaned = _clean_text(name)
    if not cleaned:
        return False
    query = """
        SELECT id FROM destinations
        WHERE (
            LOWER(TRIM(COALESCE(name, ''))) = LOWER(?)
            OR LOWER(TRIM(COALESCE(destination_name, ''))) = LOWER(?)
        )
    """
    params: List[Any] = [cleaned, cleaned]
    if exclude_id is not None:
        query += " AND id <> ?"
        params.append(int(exclude_id))
    return conn.execute(query + " LIMIT 1", params).fetchone() is not None


def _source_id_exists(
    conn: sqlite3.Connection,
    source_id: str,
    exclude_id: Optional[int] = None,
) -> bool:
    cleaned = _clean_text(source_id)
    if not cleaned:
        return False
    query = "SELECT id FROM destinations WHERE source_destination_id = ?"
    params: List[Any] = [cleaned]
    if exclude_id is not None:
        query += " AND id <> ?"
        params.append(int(exclude_id))
    return conn.execute(query + " LIMIT 1", params).fetchone() is not None


def _numeric_column_types() -> Dict[str, str]:
    return {
        column: sql_type.upper()
        for mapping in (CSV_COLUMN_TYPES, COST_COLUMN_TYPES, LEGACY_COLUMN_TYPES)
        for column, sql_type in mapping.items()
        if "REAL" in sql_type.upper() or "INTEGER" in sql_type.upper()
    }


def _coerce_numeric_values(values: Dict[str, Any]) -> None:
    numeric_types = _numeric_column_types()
    for column, value in list(values.items()):
        if column not in numeric_types:
            continue
        if value is None or str(value).strip() == "":
            values[column] = None
            continue
        try:
            if "REAL" in numeric_types[column]:
                values[column] = float(value)
            else:
                values[column] = int(float(value))
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{column.replace('_', ' ').title()} must be a number.") from exc


def create_destination(
    data: Dict[str, Any],
    db_path: str = DB_PATH,
) -> int:
    """Admin မှ destination အသစ်ထည့်ရန်။ Legacy နှင့် enriched field များကို သိမ်းသည်။"""
    init_db(db_path)
    allowed_columns = set(LEGACY_COLUMN_TYPES) | set(CSV_COLUMN_TYPES) | set(COST_COLUMN_TYPES)
    allowed_columns.add("source_destination_id")
    allowed_columns.discard("id")
    payload = _normalize_destination_values(data)
    payload["name"] = _clean_text(payload.get("name") or payload.get("destination_name"))
    if not payload["name"]:
        raise ValueError("Destination name is required.")
    if "destination_name" not in payload or not _clean_text(payload.get("destination_name")):
        payload["destination_name"] = payload["name"]

    values = {key: value for key, value in payload.items() if key in allowed_columns}
    values.pop("id", None)
    _coerce_numeric_values(values)

    conn = get_connection(db_path)
    try:
        with conn:
            if _destination_name_exists(conn, payload["name"]):
                raise ValueError("A destination with this name already exists.")
            source_id = _clean_text(values.get("source_destination_id"))
            if source_id:
                if _source_id_exists(conn, source_id):
                    raise ValueError("This destination ID is already in use.")
                values["source_destination_id"] = source_id
            else:
                values.pop("source_destination_id", None)

            columns = list(values)
            placeholders = ", ".join("?" for _ in columns)
            quoted_columns = ", ".join(f'"{column}"' for column in columns)
            cursor = conn.execute(
                f"INSERT INTO destinations ({quoted_columns}) VALUES ({placeholders})",
                [values[column] for column in columns],
            )
            new_id = int(cursor.lastrowid)
            if not source_id:
                # Custom records still get a stable public identifier. It is
                # also the key used by the image manifest.
                conn.execute(
                    "UPDATE destinations SET source_destination_id=? WHERE id=?",
                    (f"CUSTOM-{new_id}", new_id),
                )
        return new_id
    except sqlite3.IntegrityError as exc:
        raise ValueError("A destination with this unique ID already exists.") from exc
    finally:
        conn.close()

def _local_image_file_exists(value: Any) -> bool:
    """Check local image paths against persistent storage and legacy server paths."""
    for raw_value in parse_image_list(value):
        raw = str(raw_value).strip()
        if not raw or raw.startswith(("http://", "https://", "data:image/")):
            continue
        normalized = raw.replace("\\", "/")
        if normalized.startswith("data/images/"):
            candidate = os.path.join(IMAGES_DIR, normalized[len("data/images/"):])
            if os.path.isfile(candidate):
                return True
            continue
        if os.path.isabs(raw):
            legacy_root = os.environ.get("SMARTDESTINATION_LEGACY_IMAGE_DIR", "").strip()
            if legacy_root:
                try:
                    relative = os.path.relpath(raw, legacy_root)
                    if relative != os.pardir and not relative.startswith(os.pardir + os.sep):
                        persistent_candidate = os.path.join(IMAGES_DIR, relative)
                        if os.path.isfile(persistent_candidate):
                            return True
                except (OSError, ValueError):
                    pass
            if os.path.isfile(raw):
                return True
            continue
        if os.path.isfile(os.path.join(BASE_DIR, raw)):
            return True
    return False

def get_all_destinations(
    db_path: str = DB_PATH,
) -> pd.DataFrame:
    """Destination အားလုံးကို DataFrame အဖြစ် ရယူရန်။"""
    init_db(db_path)

    conn = get_connection(db_path)

    try:
        destinations = pd.read_sql_query(
            """
            SELECT *
            FROM destinations
            ORDER BY id ASC
            """,
            conn,
        )
    finally:
        conn.close()

    # Destination image manifest is maintained separately from the main
    # destination catalogue. Overlay its selected HTTP(S) image URLs at read
    # time so Streamlit Cloud does not depend on a locally updated SQLite DB.
    image_manifest_path = IMAGE_MANIFEST_PATH
    if os.path.exists(image_manifest_path) and not destinations.empty:
        try:
            image_manifest = pd.read_csv(
                image_manifest_path, encoding="utf-8-sig"
            )
            required = {"destination_id", "image_path"}
            if required.issubset(image_manifest.columns):
                image_manifest = image_manifest[
                    ["destination_id", "image_path"]
                ].copy()
                image_manifest["destination_id"] = (
                    image_manifest["destination_id"].astype("string").str.strip()
                )
                image_manifest["image_path"] = (
                    image_manifest["image_path"].fillna("").astype(str).str.strip()
                )
                image_lookup = image_manifest.set_index("destination_id")[
                    "image_path"
                ].to_dict()
                source_ids = destinations.get(
                    "source_destination_id", pd.Series("", index=destinations.index)
                ).fillna("").astype(str).str.strip()
                # Custom destinations do not have a source CSV ID, so their
                # durable manifest key is CUSTOM-<internal database id>.
                manifest_keys = source_ids.copy()
                custom_mask = manifest_keys.eq("")
                if "id" in destinations.columns:
                    manifest_keys.loc[custom_mask] = (
                        "CUSTOM-" + destinations.loc[custom_mask, "id"].astype(str)
                    )
                manifest_images = manifest_keys.map(image_lookup).fillna("")
                has_manifest_image = manifest_images.str.startswith(
                    ("http://", "https://")
                )
                if "image_path" not in destinations.columns:
                    destinations["image_path"] = ""

                # Prefer an existing DB image only when it is actually usable.
                # Local uploads on ephemeral Streamlit storage may disappear
                # after a restart; in that case restore the committed manifest.
                database_images = destinations["image_path"].fillna("").astype(str).str.strip()
                usable_database_image = database_images.str.startswith(
                    ("http://", "https://", "data:image/")
                )
                local_mask = ~usable_database_image & database_images.ne("")
                if local_mask.any():
                    local_exists = pd.Series(False, index=destinations.index)
                    local_paths = database_images[local_mask]
                    local_exists.loc[local_mask] = local_paths.map(
                        _local_image_file_exists
                    )
                    usable_database_image = usable_database_image | local_exists
                needs_manifest_image = ~usable_database_image
                apply_manifest = has_manifest_image & needs_manifest_image
                destinations.loc[apply_manifest, "image_path"] = (
                    manifest_images[apply_manifest]
                )
        except Exception:
            # Keep the destination catalogue available if the optional image
            # manifest is absent or malformed.
            pass

    return destinations

def get_destination_by_id(
    dest_id: int,
    db_path: str = DB_PATH,
) -> Optional[Dict[str, Any]]:
    """Database ရဲ့ internal ID ဖြင့် ရှာရန်။"""
    init_db(db_path)

    conn = get_connection(db_path)

    try:
        row = conn.execute(
            """
            SELECT *
            FROM destinations
            WHERE id = ?
            """,
            (int(dest_id),),
        ).fetchone()

        return dict(row) if row else None

    finally:
        conn.close()

def get_destination_by_source_id(
    source_id: str,
    db_path: str = DB_PATH,
) -> Optional[Dict[str, Any]]:
    """CSV dataset ရဲ့ destination_id (ဥပမာ MM001) ဖြင့် ရှာရန်။"""
    init_db(db_path)

    conn = get_connection(db_path)

    try:
        row = conn.execute(
            """
            SELECT *
            FROM destinations
            WHERE source_destination_id = ?
            """,
            (str(source_id).strip(),),
        ).fetchone()

        return dict(row) if row else None

    finally:
        conn.close()

def update_destination(
    dest_id: int,
    data: Dict[str, Any],
    db_path: str = DB_PATH,
) -> bool:
    """Update supplied legacy and enriched destination fields using a whitelist."""
    init_db(db_path)

    allowed_columns = set(LEGACY_COLUMN_TYPES) | set(CSV_COLUMN_TYPES) | set(COST_COLUMN_TYPES)
    allowed_columns.add("source_destination_id")
    allowed_columns.discard("id")
    payload = _normalize_destination_values(data)
    updates = {column: value for column, value in payload.items() if column in allowed_columns}

    # Keep the paired public/legacy columns aligned even when only one was sent.
    for primary, secondary in _FIELD_PAIRS:
        if secondary == "township":
            continue
        if primary in data:
            updates[secondary] = updates.get(primary, data.get(primary))

    if not updates:
        return False

    if "name" in updates:
        updates["name"] = _clean_text(updates["name"])
        if not updates["name"]:
            raise ValueError("Destination name cannot be empty.")
        updates["destination_name"] = updates["name"]
    if "source_destination_id" in updates:
        updates["source_destination_id"] = _clean_text(updates["source_destination_id"]) or None

    _coerce_numeric_values(updates)

    conn = get_connection(db_path)
    try:
        with conn:
            if "name" in updates and _destination_name_exists(
                conn, updates["name"], exclude_id=dest_id
            ):
                raise ValueError("A destination with this name already exists.")
            if updates.get("source_destination_id") and _source_id_exists(
                conn, updates["source_destination_id"], exclude_id=dest_id
            ):
                raise ValueError("This destination ID is already in use.")

            assignments = ", ".join(f'"{column}" = ?' for column in updates)
            values = list(updates.values()) + [int(dest_id)]
            cursor = conn.execute(
                f"UPDATE destinations SET {assignments} WHERE id = ?",
                values,
            )
            if cursor.rowcount == 0:
                return False
        return True
    except sqlite3.IntegrityError as exc:
        raise ValueError("A destination with this unique ID already exists.") from exc
    finally:
        conn.close()


def delete_destination(
    dest_id: int,
    db_path: str = DB_PATH,
) -> bool:
    """Internal database ID ဖြင့် destination နှင့် ၎င်း၏ related records ဖျက်ရန်။"""
    init_db(db_path)

    conn = get_connection(db_path)

    try:
        with conn:
            row = conn.execute(
                "SELECT id, source_destination_id FROM destinations WHERE id = ?",
                (int(dest_id),),
            ).fetchone()
            if not row:
                return False

            source_id = _clean_text(row["source_destination_id"])
            conn.execute(
                """
                DELETE FROM destination_aliases
                WHERE destination_db_id = ?
                   OR (source_destination_id IS NOT NULL AND source_destination_id = ?)
                """,
                (int(dest_id), source_id or "__no_source_id__"),
            )

            # Activity rows use the public CSV id (MM001) rather than the
            # internal database id. Remove both forms for this destination only.
            event_keys = [key for key in (source_id, str(dest_id)) if key]
            if event_keys:
                placeholders = ", ".join("?" for _ in event_keys)
                try:
                    conn.execute(
                        f"DELETE FROM live_user_events WHERE destination_id IN ({placeholders})",
                        event_keys,
                    )
                except sqlite3.OperationalError:
                    # Older databases may not have the activity table yet.
                    pass

            cursor = conn.execute("DELETE FROM destinations WHERE id = ?", (int(dest_id),))
            if cursor.rowcount == 0:
                return False
        return True
    finally:
        conn.close()