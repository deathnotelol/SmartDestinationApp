import json
import os
import sqlite3
from typing import Any, Dict, List, Optional
import pandas as pd

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "database", "travel_project.db")
IMAGES_DIR = os.path.join(BASE_DIR, "data", "images")


def parse_image_list(raw_val: Any) -> List[str]:
    """DB ထဲက image_path value (JSON list, comma-separated, သို့မဟုတ် single path) ကို list[str] ပြောင်းသည်။"""
    if raw_val is None:
        return []
    if isinstance(raw_val, list):
        return [str(x).strip() for x in raw_val if str(x).strip()]

    s = str(raw_val).strip()
    if not s:
        return []

    if s.startswith("["):
        try:
            parsed = json.loads(s)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except json.JSONDecodeError:
            pass

    if "," in s:
        return [part.strip() for part in s.split(",") if part.strip()]

    return [s]


def serialize_image_list(images: List[str]) -> str:
    """List[str] ကို SQLite ထဲ သိမ်းရန် JSON string ပြောင်းသည်။"""
    cleaned = []
    for item in images:
        p = str(item).strip().replace("\\", "/")
        if p and p not in cleaned:
            cleaned.append(p)
    return json.dumps(cleaned, ensure_ascii=False)


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str = DB_PATH) -> None:
    conn = get_connection(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS destinations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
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
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(destinations)").fetchall()]
        if "image_path" not in cols:
            conn.execute("ALTER TABLE destinations ADD COLUMN image_path TEXT NOT NULL DEFAULT ''")
        conn.commit()
    finally:
        conn.close()


def _normalize_images_field(data: Dict[str, Any]) -> str:
    if "images" in data and isinstance(data["images"], list):
        return serialize_image_list(data["images"])
    return serialize_image_list(parse_image_list(data.get("image_path", "")))


def create_destination(data: Dict[str, Any], db_path: str = DB_PATH) -> int:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        img_serialized = _normalize_images_field(data)
        cursor = conn.execute(
            """
            INSERT INTO destinations (
                name, region, category, tags, budget, est_cost_mmk,
                season, recommended_days, hotel_name, rating, description, image_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(data["name"]).strip(),
                str(data.get("region", "Myanmar")).strip() or "Myanmar",
                str(data.get("category", "Nature")).strip() or "Nature",
                str(data.get("tags", "")).strip(),
                str(data.get("budget", "Medium")).strip() or "Medium",
                int(data.get("est_cost_mmk", 75000)),
                str(data.get("season", "All")).strip() or "All",
                int(data.get("recommended_days", 2)),
                str(data.get("hotel_name", "")).strip(),
                float(data.get("rating", 4.5)),
                str(data.get("description", "")).strip(),
                img_serialized,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)
    finally:
        conn.close()


def get_all_destinations(db_path: str = DB_PATH) -> pd.DataFrame:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        return pd.read_sql_query("SELECT * FROM destinations ORDER BY id ASC", conn)
    finally:
        conn.close()


def get_destination_by_id(dest_id: int, db_path: str = DB_PATH) -> Optional[Dict[str, Any]]:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        row = conn.execute("SELECT * FROM destinations WHERE id = ?", (int(dest_id),)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_destination(dest_id: int, data: Dict[str, Any], db_path: str = DB_PATH) -> bool:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        img_serialized = _normalize_images_field(data)
        cursor = conn.execute(
            """
            UPDATE destinations
            SET name = ?, region = ?, category = ?, tags = ?, budget = ?,
                est_cost_mmk = ?, season = ?, recommended_days = ?,
                hotel_name = ?, rating = ?, description = ?, image_path = ?
            WHERE id = ?
            """,
            (
                str(data["name"]).strip(),
                str(data.get("region", "Myanmar")).strip() or "Myanmar",
                str(data.get("category", "Nature")).strip() or "Nature",
                str(data.get("tags", "")).strip(),
                str(data.get("budget", "Medium")).strip() or "Medium",
                int(data.get("est_cost_mmk", 75000)),
                str(data.get("season", "All")).strip() or "All",
                int(data.get("recommended_days", 2)),
                str(data.get("hotel_name", "")).strip(),
                float(data.get("rating", 4.5)),
                str(data.get("description", "")).strip(),
                img_serialized,
                int(dest_id),
            ),
        )
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def delete_destination(dest_id: int, db_path: str = DB_PATH) -> bool:
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        cursor = conn.execute("DELETE FROM destinations WHERE id = ?", (int(dest_id),))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()