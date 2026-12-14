
"""Database-backed Myanmar/English language mapping for SmartDestinationApp."""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from typing import Any, Dict, List, Optional

from src.database import (
    DB_PATH,
    get_connection,
    init_db,
    get_all_destinations,
    get_destination_by_source_id,
)

def normalize_text(value: Any) -> str:
    text = unicodedata.normalize("NFC", str(value or ""))
    return re.sub(r"\s+", " ", text.strip()).casefold()

def _clean(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in ("nan", "none") else text

def _get_destination_by_db_id(
    destination_db_id: int,
    db_path: str = DB_PATH,
) -> Optional[Dict[str, Any]]:
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM destinations WHERE id = ?",
            (int(destination_db_id),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def _get_alias_destination(
    alias: Dict[str, Any],
    db_path: str = DB_PATH,
) -> Optional[Dict[str, Any]]:
    """Resolve an alias using the local DB ID first, then source ID."""
    destination_db_id = alias.get("destination_db_id")

    if destination_db_id is not None:
        destination = _get_destination_by_db_id(
            destination_db_id, db_path
        )
        if destination:
            return destination

    source_id = _clean(alias.get("source_destination_id"))
    if source_id:
        return get_destination_by_source_id(source_id, db_path)

    return None

def _destination_english_name(destination: Dict[str, Any]) -> str:
    return (
        _clean(destination.get("destination_name"))
        or _clean(destination.get("name"))
    )

# ---------------------------------------------------------
# Database tables
# ---------------------------------------------------------

def init_language_tables(db_path: str = DB_PATH) -> None:
    """Create language tables and add DB ID support without deleting data."""
    init_db(db_path)

    conn = get_connection(db_path)

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS destination_aliases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_destination_id TEXT NOT NULL DEFAULT '',
                language_code TEXT NOT NULL DEFAULT 'my',
                alias TEXT NOT NULL,
                normalized_alias TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(language_code, normalized_alias)
            )
        """)

        # Existing table ကို မဖျက်ဘဲ local destination ID ထည့်ခြင်း။
        columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(destination_aliases)"
            ).fetchall()
        }

        if "destination_db_id" not in columns:
            conn.execute("""
                ALTER TABLE destination_aliases
                ADD COLUMN destination_db_id INTEGER
            """)

        # Old aliases တွေကို source ID ကနေ local DB ID နဲ့ ချိတ်ခြင်း။
        conn.execute("""
            UPDATE destination_aliases
            SET destination_db_id = (
                SELECT destinations.id
                FROM destinations
                WHERE destinations.source_destination_id =
                      destination_aliases.source_destination_id
                LIMIT 1
            )
            WHERE destination_db_id IS NULL
              AND source_destination_id != ''
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_destination_aliases_source_id
            ON destination_aliases(source_destination_id)
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_destination_aliases_db_id
            ON destination_aliases(destination_db_id)
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS term_translations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type TEXT NOT NULL,
                english_value TEXT NOT NULL,
                language_code TEXT NOT NULL DEFAULT 'my',
                translated_value TEXT NOT NULL,
                normalized_translation TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(entity_type, language_code, normalized_translation),
                UNIQUE(entity_type, language_code, english_value)
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_term_translations_lookup
            ON term_translations(entity_type, language_code)
        """)

        conn.commit()

    finally:
        conn.close()

# ---------------------------------------------------------
# Destination alias CRUD
# ---------------------------------------------------------

def create_destination_alias(
    source_destination_id: Optional[str],
    language_code: str,
    alias: str,
    db_path: str = DB_PATH,
    destination_db_id: Optional[int] = None,
) -> int:
    init_language_tables(db_path)

    source_id = _clean(source_destination_id)
    language = _clean(language_code).lower()
    value = _clean(alias)

    if not language or not value:
        raise ValueError("language_code and alias are required")

    if not source_id and destination_db_id is None:
        raise ValueError("source_destination_id or destination_db_id is required")

    conn = get_connection(db_path)

    try:
        cur = conn.execute("""
            INSERT INTO destination_aliases (
                source_destination_id,
                destination_db_id,
                language_code,
                alias,
                normalized_alias
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            source_id,
            destination_db_id,
            language,
            value,
            normalize_text(value),
        ))

        conn.commit()
        return int(cur.lastrowid)

    finally:
        conn.close()

def get_destination_aliases(
    source_destination_id: Optional[str] = None,
    language_code: Optional[str] = None,
    db_path: str = DB_PATH,
    destination_db_id: Optional[int] = None,
) -> List[Dict[str, Any]]:
    init_language_tables(db_path)

    where = []
    params = []

    if source_destination_id:
        where.append("source_destination_id = ?")
        params.append(_clean(source_destination_id))

    if language_code:
        where.append("language_code = ?")
        params.append(_clean(language_code).lower())

    if destination_db_id is not None:
        where.append("destination_db_id = ?")
        params.append(int(destination_db_id))

    sql = "SELECT * FROM destination_aliases"

    if where:
        sql += " WHERE " + " AND ".join(where)

    sql += " ORDER BY LENGTH(alias) DESC, id"

    conn = get_connection(db_path)

    try:
        return [
            dict(row)
            for row in conn.execute(sql, params).fetchall()
        ]
    finally:
        conn.close()

def update_destination_alias(
    alias_id: int,
    source_destination_id: Optional[str],
    language_code: str,
    alias: str,
    db_path: str = DB_PATH,
    destination_db_id: Optional[int] = None,
) -> bool:
    init_language_tables(db_path)

    value = _clean(alias)
    if not value:
        raise ValueError("alias is required")

    conn = get_connection(db_path)

    try:
        cur = conn.execute("""
            UPDATE destination_aliases
            SET source_destination_id = ?,
                destination_db_id = ?,
                language_code = ?,
                alias = ?,
                normalized_alias = ?
            WHERE id = ?
        """, (
            _clean(source_destination_id),
            destination_db_id,
            _clean(language_code).lower(),
            value,
            normalize_text(value),
            int(alias_id),
        ))

        conn.commit()
        return cur.rowcount > 0

    finally:
        conn.close()

def delete_destination_alias(
    alias_id: int,
    db_path: str = DB_PATH,
) -> bool:
    init_language_tables(db_path)

    conn = get_connection(db_path)

    try:
        cur = conn.execute(
            "DELETE FROM destination_aliases WHERE id = ?",
            (int(alias_id),),
        )

        conn.commit()
        return cur.rowcount > 0

    finally:
        conn.close()

# ---------------------------------------------------------
# Translation CRUD
# ---------------------------------------------------------

def create_term_translation(
    entity_type: str,
    english_value: str,
    language_code: str,
    translated_value: str,
    db_path: str = DB_PATH,
) -> int:
    init_language_tables(db_path)

    entity = _clean(entity_type).lower()
    english = _clean(english_value)
    language = _clean(language_code).lower()
    translated = _clean(translated_value)

    if not all((entity, english, language, translated)):
        raise ValueError("All translation fields are required")

    conn = get_connection(db_path)

    try:
        cur = conn.execute("""
            INSERT INTO term_translations (
                entity_type,
                english_value,
                language_code,
                translated_value,
                normalized_translation
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            entity,
            english,
            language,
            translated,
            normalize_text(translated),
        ))

        conn.commit()
        return int(cur.lastrowid)

    finally:
        conn.close()

def get_term_translations(
    entity_type: Optional[str] = None,
    language_code: Optional[str] = None,
    db_path: str = DB_PATH,
) -> List[Dict[str, Any]]:
    init_language_tables(db_path)

    where = []
    params = []

    if entity_type:
        where.append("entity_type = ?")
        params.append(_clean(entity_type).lower())

    if language_code:
        where.append("language_code = ?")
        params.append(_clean(language_code).lower())

    sql = "SELECT * FROM term_translations"

    if where:
        sql += " WHERE " + " AND ".join(where)

    sql += " ORDER BY LENGTH(translated_value) DESC, id"

    conn = get_connection(db_path)

    try:
        return [
            dict(row)
            for row in conn.execute(sql, params).fetchall()
        ]
    finally:
        conn.close()

def update_term_translation(
    translation_id: int,
    entity_type: str,
    english_value: str,
    language_code: str,
    translated_value: str,
    db_path: str = DB_PATH,
) -> bool:
    init_language_tables(db_path)

    translated = _clean(translated_value)

    if not translated:
        raise ValueError("translated_value is required")

    conn = get_connection(db_path)

    try:
        cur = conn.execute("""
            UPDATE term_translations
            SET entity_type = ?,
                english_value = ?,
                language_code = ?,
                translated_value = ?,
                normalized_translation = ?
            WHERE id = ?
        """, (
            _clean(entity_type).lower(),
            _clean(english_value),
            _clean(language_code).lower(),
            translated,
            normalize_text(translated),
            int(translation_id),
        ))

        conn.commit()
        return cur.rowcount > 0

    finally:
        conn.close()

def delete_term_translation(
    translation_id: int,
    db_path: str = DB_PATH,
) -> bool:
    init_language_tables(db_path)

    conn = get_connection(db_path)

    try:
        cur = conn.execute(
            "DELETE FROM term_translations WHERE id = ?",
            (int(translation_id),),
        )

        conn.commit()
        return cur.rowcount > 0

    finally:
        conn.close()

# ---------------------------------------------------------
# Destination lookup and query normalization
# ---------------------------------------------------------

def resolve_destination_name(
    text: str,
    language_code: str = "my",
    db_path: str = DB_PATH,
) -> Optional[str]:
    query = normalize_text(text)

    if not query:
        return None

    aliases = get_destination_aliases(
        language_code=language_code,
        db_path=db_path,
    )

    for alias in aliases:
        normalized_alias = alias.get("normalized_alias", "")

        if normalized_alias and normalized_alias in query:
            destination = _get_alias_destination(alias, db_path)

            if destination:
                name = _destination_english_name(destination)
                if name:
                    return name

    return None

# Alias and translation rows are shared catalogue data. Building the
# replacement list resolves every alias against the destination table (about
# a thousand lookups), so it is cached per database/language and reused until
# an admin catalogue change explicitly clears it.
_QUERY_REPLACEMENTS_CACHE: Dict[tuple, tuple] = {}


def clear_language_mapping_caches() -> None:
    """Drop cached alias/translation replacements after catalogue changes."""
    _QUERY_REPLACEMENTS_CACHE.clear()


def _query_replacements(
    language_code: str,
    db_path: str,
) -> tuple:
    cache_key = (str(db_path), str(language_code or ""))
    cached = _QUERY_REPLACEMENTS_CACHE.get(cache_key)
    if cached is not None:
        return cached

    replacements = []

    aliases = get_destination_aliases(
        language_code=language_code,
        db_path=db_path,
    )

    for alias in aliases:
        destination = _get_alias_destination(alias, db_path)

        if destination:
            english_name = _destination_english_name(destination)

            if english_name:
                replacements.append((
                    alias["alias"],
                    english_name,
                ))

    translations = get_term_translations(
        language_code=language_code,
        db_path=db_path,
    )

    for item in translations:
        replacements.append((
            item["translated_value"],
            item["english_value"],
        ))

    # Include built-in vocabulary even when the local SQLite translation
    # table has not yet been re-seeded after a code update.
    for _entity, english_value, translated_value in DEFAULT_TERM_TRANSLATIONS:
        replacements.append((translated_value, english_value))
    replacements.extend(DEFAULT_QUERY_SYNONYMS)

    # Longer terms first to avoid partial replacement. The sort is part of the
    # cached value, not repeated on every query.
    ordered = tuple(sorted(
        replacements,
        key=lambda item: len(item[0]),
        reverse=True,
    ))
    _QUERY_REPLACEMENTS_CACHE[cache_key] = ordered
    return ordered


def normalize_query_to_english(
    text: str,
    language_code: str = "my",
    db_path: str = DB_PATH,
) -> str:
    result = str(text or "")
    replacements = _query_replacements(language_code, db_path)

    # Longer terms first to avoid partial replacement.
    for source, target in replacements:
        if source:
            result = re.sub(
                re.escape(source),
                lambda _match, value=target: value,
                result,
                flags=re.IGNORECASE,
            )

    return result

# ---------------------------------------------------------
# Default Myanmar translations
# ---------------------------------------------------------

DEFAULT_QUERY_SYNONYMS = [
    # Explicit destination/locality aliases used by the Myanmar catalogue.
    ("ချောင်းသာ", "Chaung Tha"),
    ("ငွေဆောင်", "Ngwe Saung"),
    ("ပုသိမ်", "Pathein"),
    # Travel intent and activity vocabulary used by the destination corpus.
    ("နာမည်ကြီး", "popular famous"),
    ("လူသိများ", "popular well-known"),
    ("အထင်ကရ", "famous iconic"),
    ("ထင်ရှား", "notable famous"),
    ("နေရာတွေ", "places attractions"),
    ("နေရာများ", "places attractions"),
    ("မိသားစုနဲ့", "family-friendly"),
    ("မိသားစု", "family-friendly"),
    ("အပန်းဖြေ", "relaxing"),
    ("အေးချမ်း", "peaceful relaxing"),
    ("ပျားရည်ဆမ်း", "honeymoon romantic"),
    ("ဟန်းနီးမွန်း", "honeymoon romantic"),
    ("စုံတွဲ", "couples romantic"),
    ("တောင်တက်ခရီး", "trekking hiking"),
    ("တောင်တက်", "trekking hiking"),
    ("စွန့်စားခန်း", "adventure"),
    ("ရေတံခွန်", "waterfall"),
    ("စခန်းချ", "camping"),
    ("ဓာတ်ပုံရိုက်", "photography sightseeing"),
    ("ဒေသခံအစားအစာ", "local food"),
    ("အစားအသောက်", "food cuisine"),
    ("ဘုရားဖူး", "religious pilgrimage"),
    ("ရှေးဟောင်း", "historical heritage"),
    ("သဘာဝအလှ", "nature scenic"),
    ("ကမ်းခြေ", "beach seaside"),
    ("ပင်လယ်", "sea beach"),
    ("ကျွန်း", "island beach"),
    ("စျေးသက်သာ", "budget affordable cheap"),
    ("ဈေးသက်သာ", "budget affordable cheap"),
    ("ငွေနည်း", "low budget affordable"),
]

DEFAULT_TERM_TRANSLATIONS = [
    ("category", "Nature", "သဘာဝ"),
    ("category", "Culture", "ယဉ်ကျေးမှု"),
    ("category", "Religious", "ဘာသာရေး"),
    ("category", "History", "သမိုင်းဝင်"),
    ("category", "Beach", "ကမ်းခြေ"),
    ("category", "Adventure", "စွန့်စားခန်း"),

    ("landscape", "Lake", "ရေကန်"),
    ("landscape", "Mountain", "တောင်"),
    ("landscape", "Beach", "ကမ်းခြေ"),

    ("budget", "Low", "ဘတ်ဂျက်နည်း"),
    ("budget", "Medium", "အလယ်အလတ်ဘတ်ဂျက်"),
    ("budget", "High", "ဘတ်ဂျက်မြင့်"),

    ("season", "Winter", "ဆောင်းရာသီ"),
    ("season", "Summer", "နွေရာသီ"),
    ("season", "Rainy", "မိုးရာသီ"),

    ("region", "Shan State", "ရှမ်းပြည်နယ်"),
    ("region", "Kachin State", "ကချင်ပြည်နယ်"),
    ("region", "Mandalay Region", "မန္တလေးတိုင်းဒေသကြီး"),
    ("region", "Mandalay Region", "မန္တလေးတိုင်း"),
    ("region", "Mandalay Region", "မန္တလေး"),
    ("region", "Yangon Region", "ရန်ကုန်တိုင်းဒေသကြီး"),
    ("region", "Bago Region", "ပဲခူးတိုင်းဒေသကြီး"),
    ("region", "Sagaing Region", "စစ်ကိုင်းတိုင်းဒေသကြီး"),
    ("region", "Tanintharyi Region", "တနင်္သာရီတိုင်းဒေသကြီး"),
    ("region", "Ayeyarwady Region", "ဧရာဝတီတိုင်းဒေသကြီး"),
    ("region", "Ayeyarwady Region", "ဧရာဝတီတိုင်း"),
    ("region", "Rakhine State", "ရခိုင်ပြည်နယ်"),
    ("region", "Mon State", "မွန်ပြည်နယ်"),
    ("region", "Chin State", "ချင်းပြည်နယ်"),
    ("region", "Kayah State", "ကယားပြည်နယ်"),
    ("region", "Kayin State", "ကရင်ပြည်နယ်"),
]

def seed_default_language_mappings(
    db_path: str = DB_PATH,
) -> Dict[str, int]:
    """
    Seed basic Myanmar aliases and translations.
    Safe to run repeatedly.
    """
    init_language_tables(db_path)

    aliases_added = 0
    translations_added = 0

    df = get_all_destinations(db_path)

    if not df.empty:
        # Prefer records with source IDs for duplicate destinations.
        if "source_destination_id" in df.columns:
            df["_has_source_id"] = (
                df["source_destination_id"]
                .apply(lambda value: bool(_clean(value)))
            )
            df = df.sort_values(
                "_has_source_id",
                ascending=False,
            )

        for _, row in df.iterrows():
            destination_name = (
                _clean(row.get("destination_name"))
                or _clean(row.get("name"))
            )

            normalized_name = normalize_text(destination_name)

            if normalized_name == "bagan":
                aliases = ("ပုဂံ", "ပုဂံမြို့ဟောင်း")

            elif normalized_name == "inle lake":
                aliases = ("အင်းလေးကန်", "အင်းလေး", "အင်းလေးရေကန်")

            else:
                continue

            source_id = _clean(
                row.get("source_destination_id")
            )
            db_id = row.get("id")

            if db_id is None:
                continue

            for alias in aliases:
                try:
                    create_destination_alias(
                        source_destination_id=source_id,
                        language_code="my",
                        alias=alias,
                        db_path=db_path,
                        destination_db_id=int(db_id),
                    )
                    aliases_added += 1

                except sqlite3.IntegrityError:
                    # Existing alias ကို ထပ်မထည့်ပါ။
                    pass

    for entity, english, translated in DEFAULT_TERM_TRANSLATIONS:
        try:
            create_term_translation(
                entity,
                english,
                "my",
                translated,
                db_path,
            )
            translations_added += 1

        except sqlite3.IntegrityError:
            # Existing translation ကို ထပ်မထည့်ပါ။
            pass

    return {
        "aliases_inserted": aliases_added,
        "translations_inserted": translations_added,
    }