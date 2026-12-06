"""Database-backed Myanmar/English language mapping for SmartDestinationApp."""
from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional

from src.database import (
    DB_PATH, get_connection, init_db, get_all_destinations,
    get_destination_by_source_id,
)


def normalize_text(value: Any) -> str:
    text = unicodedata.normalize("NFC", str(value or ""))
    return re.sub(r"\s+", " ", text.strip()).casefold()


def init_language_tables(db_path: str = DB_PATH) -> None:
    """Create mapping tables without altering or deleting existing destinations."""
    init_db(db_path)
    conn = get_connection(db_path)
    try:
        conn.execute("""CREATE TABLE IF NOT EXISTS destination_aliases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_destination_id TEXT NOT NULL,
            language_code TEXT NOT NULL DEFAULT 'my',
            alias TEXT NOT NULL,
            normalized_alias TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(language_code, normalized_alias)
        )""")
        conn.execute("""CREATE INDEX IF NOT EXISTS idx_destination_aliases_source_id
            ON destination_aliases(source_destination_id)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS term_translations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_type TEXT NOT NULL,
            english_value TEXT NOT NULL,
            language_code TEXT NOT NULL DEFAULT 'my',
            translated_value TEXT NOT NULL,
            normalized_translation TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(entity_type, language_code, normalized_translation),
            UNIQUE(entity_type, language_code, english_value)
        )""")
        conn.execute("""CREATE INDEX IF NOT EXISTS idx_term_translations_lookup
            ON term_translations(entity_type, language_code)""")
        conn.commit()
    finally:
        conn.close()


# Destination alias CRUD

def create_destination_alias(source_destination_id: str, language_code: str,
                             alias: str, db_path: str = DB_PATH) -> int:
    init_language_tables(db_path)
    source_id, language, value = str(source_destination_id or '').strip(), str(language_code or '').strip().lower(), str(alias or '').strip()
    if not source_id or not language or not value:
        raise ValueError('source_destination_id, language_code and alias are required')
    conn = get_connection(db_path)
    try:
        cur = conn.execute("INSERT INTO destination_aliases(source_destination_id,language_code,alias,normalized_alias) VALUES(?,?,?,?)",
                           (source_id, language, value, normalize_text(value)))
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()


def get_destination_aliases(source_destination_id: Optional[str] = None,
                            language_code: Optional[str] = None,
                            db_path: str = DB_PATH) -> List[Dict[str, Any]]:
    init_language_tables(db_path)
    where, params = [], []
    if source_destination_id:
        where.append('source_destination_id = ?'); params.append(str(source_destination_id).strip())
    if language_code:
        where.append('language_code = ?'); params.append(str(language_code).strip().lower())
    sql = 'SELECT * FROM destination_aliases' + ((' WHERE ' + ' AND '.join(where)) if where else '') + ' ORDER BY LENGTH(alias) DESC, id'
    conn = get_connection(db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def update_destination_alias(alias_id: int, source_destination_id: str,
                             language_code: str, alias: str,
                             db_path: str = DB_PATH) -> bool:
    init_language_tables(db_path)
    value = str(alias or '').strip()
    if not value:
        raise ValueError('alias is required')
    conn = get_connection(db_path)
    try:
        cur = conn.execute("UPDATE destination_aliases SET source_destination_id=?, language_code=?, alias=?, normalized_alias=? WHERE id=?",
                           (str(source_destination_id).strip(), str(language_code).strip().lower(), value, normalize_text(value), int(alias_id)))
        conn.commit(); return cur.rowcount > 0
    finally:
        conn.close()


def delete_destination_alias(alias_id: int, db_path: str = DB_PATH) -> bool:
    init_language_tables(db_path); conn = get_connection(db_path)
    try:
        cur = conn.execute('DELETE FROM destination_aliases WHERE id=?', (int(alias_id),))
        conn.commit(); return cur.rowcount > 0
    finally:
        conn.close()


# Translation CRUD

def create_term_translation(entity_type: str, english_value: str,
                             language_code: str, translated_value: str,
                             db_path: str = DB_PATH) -> int:
    init_language_tables(db_path)
    entity, english = str(entity_type or '').strip().lower(), str(english_value or '').strip()
    language, translated = str(language_code or '').strip().lower(), str(translated_value or '').strip()
    if not all((entity, english, language, translated)):
        raise ValueError('All translation fields are required')
    conn = get_connection(db_path)
    try:
        cur = conn.execute("INSERT INTO term_translations(entity_type,english_value,language_code,translated_value,normalized_translation) VALUES(?,?,?,?,?)",
                           (entity, english, language, translated, normalize_text(translated)))
        conn.commit(); return int(cur.lastrowid)
    finally:
        conn.close()


def get_term_translations(entity_type: Optional[str] = None,
                          language_code: Optional[str] = None,
                          db_path: str = DB_PATH) -> List[Dict[str, Any]]:
    init_language_tables(db_path)
    where, params = [], []
    if entity_type:
        where.append('entity_type=?'); params.append(str(entity_type).strip().lower())
    if language_code:
        where.append('language_code=?'); params.append(str(language_code).strip().lower())
    sql = 'SELECT * FROM term_translations' + ((' WHERE ' + ' AND '.join(where)) if where else '') + ' ORDER BY LENGTH(translated_value) DESC, id'
    conn = get_connection(db_path)
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def update_term_translation(translation_id: int, entity_type: str,
                            english_value: str, language_code: str,
                            translated_value: str, db_path: str = DB_PATH) -> bool:
    init_language_tables(db_path)
    translated = str(translated_value or '').strip()
    if not translated:
        raise ValueError('translated_value is required')
    conn = get_connection(db_path)
    try:
        cur = conn.execute("UPDATE term_translations SET entity_type=?, english_value=?, language_code=?, translated_value=?, normalized_translation=? WHERE id=?",
                           (str(entity_type).strip().lower(), str(english_value).strip(), str(language_code).strip().lower(), translated, normalize_text(translated), int(translation_id)))
        conn.commit(); return cur.rowcount > 0
    finally:
        conn.close()


def delete_term_translation(translation_id: int, db_path: str = DB_PATH) -> bool:
    init_language_tables(db_path); conn = get_connection(db_path)
    try:
        cur = conn.execute('DELETE FROM term_translations WHERE id=?', (int(translation_id),))
        conn.commit(); return cur.rowcount > 0
    finally:
        conn.close()


# Lookup and query normalization

def resolve_destination_name(text: str, language_code: str = 'my',
                              db_path: str = DB_PATH) -> Optional[str]:
    query = normalize_text(text)
    if not query:
        return None
    for alias in get_destination_aliases(language_code=language_code, db_path=db_path):
        if alias['normalized_alias'] and alias['normalized_alias'] in query:
            dest = get_destination_by_source_id(alias['source_destination_id'], db_path)
            if dest:
                name = dest.get('destination_name') or dest.get('name')
                if name:
                    return str(name).strip()
    return None


def normalize_query_to_english(text: str, language_code: str = 'my',
                               db_path: str = DB_PATH) -> str:
    result = str(text or '')
    replacements = []
    for alias in get_destination_aliases(language_code=language_code, db_path=db_path):
        dest = get_destination_by_source_id(alias['source_destination_id'], db_path)
        if dest:
            name = dest.get('destination_name') or dest.get('name')
            if name:
                replacements.append((alias['alias'], str(name)))
    for item in get_term_translations(language_code=language_code, db_path=db_path):
        replacements.append((item['translated_value'], item['english_value']))
    for source, target in sorted(replacements, key=lambda x: len(x[0]), reverse=True):
        result = re.sub(re.escape(source), lambda _m, v=target: v, result, flags=re.IGNORECASE)
    return result


DEFAULT_TERM_TRANSLATIONS = [
    ('category','Nature','သဘာဝ'), ('category','Culture','ယဉ်ကျေးမှု'),
    ('category','Religious','ဘာသာရေး'), ('category','History','သမိုင်းဝင်'),
    ('category','Beach','ကမ်းခြေ'), ('category','Adventure','စွန့်စားခန်း'),
    ('landscape','Lake','ရေကန်'), ('landscape','Mountain','တောင်'),
    ('landscape','Beach','ကမ်းခြေ'), ('budget','Low','ဘတ်ဂျက်နည်း'),
    ('budget','Medium','အလယ်အလတ်ဘတ်ဂျက်'), ('budget','High','ဘတ်ဂျက်မြင့်'),
    ('season','Winter','ဆောင်းရာသီ'), ('season','Summer','နွေရာသီ'),
    ('season','Rainy','မိုးရာသီ'), ('region','Shan State','ရှမ်းပြည်နယ်'),
    ('region','Kachin State','ကချင်ပြည်နယ်'), ('region','Mandalay Region','မန္တလေးတိုင်းဒေသကြီး'),
    ('region','Yangon Region','ရန်ကုန်တိုင်းဒေသကြီး'), ('region','Bago Region','ပဲခူးတိုင်းဒေသကြီး'),
    ('region','Sagaing Region','စစ်ကိုင်းတိုင်းဒေသကြီး'), ('region','Tanintharyi Region','တနင်္သာရီတိုင်းဒေသကြီး'),
    ('region','Ayeyarwady Region','ဧရာဝတီတိုင်းဒေသကြီး'), ('region','Rakhine State','ရခိုင်ပြည်နယ်'),
    ('region','Mon State','မွန်ပြည်နယ်'), ('region','Chin State','ချင်းပြည်နယ်'),
    ('region','Kayah State','ကယားပြည်နယ်'), ('region','Kayin State','ကရင်ပြည်နယ်'),
]


def seed_default_language_mappings(db_path: str = DB_PATH) -> Dict[str, int]:
    """Seed starter Myanmar translations and Inle Lake aliases; safe to rerun."""
    init_language_tables(db_path)
    aliases_added = translations_added = 0
    df = get_all_destinations(db_path)
    if not df.empty and 'source_destination_id' in df.columns:
        name_col = 'destination_name' if 'destination_name' in df.columns else 'name'
        matches = df[df[name_col].fillna('').astype(str).str.casefold() == 'inle lake']
        for _, row in matches.iterrows():
            source_id = str(row.get('source_destination_id') or '').strip()
            if not source_id:
                continue
            for alias in ('အင်းလေးကန်', 'အင်းလေး', 'အင်းလေးရေကန်'):
                try:
                    create_destination_alias(source_id, 'my', alias, db_path)
                    aliases_added += 1
                except Exception as exc:
                    if 'UNIQUE constraint failed' not in str(exc):
                        raise
    for entity, english, translated in DEFAULT_TERM_TRANSLATIONS:
        try:
            create_term_translation(entity, english, 'my', translated, db_path)
            translations_added += 1
        except Exception as exc:
            if 'UNIQUE constraint failed' not in str(exc):
                raise
    return {'aliases_inserted': aliases_added, 'translations_inserted': translations_added}
