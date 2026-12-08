"""SQLite evidence memory for destination-related web findings.

Search results are stored as UNVERIFIED evidence. The relevance score returned
by a search provider is not a factual-accuracy probability.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from src.database import DB_PATH, get_connection


def init_knowledge_store(db_path: str = DB_PATH) -> None:
    """Create the evidence table without modifying existing destination rows."""
    conn = get_connection(db_path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS destination_knowledge (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                destination_id TEXT NOT NULL,
                attribute TEXT NOT NULL DEFAULT 'web_evidence',
                value TEXT NOT NULL,
                source_url TEXT NOT NULL,
                source_title TEXT NOT NULL DEFAULT '',
                source_provider TEXT NOT NULL DEFAULT 'tavily',
                search_query TEXT NOT NULL DEFAULT '',
                relevance_score REAL NOT NULL DEFAULT 0,
                confidence_score REAL NOT NULL DEFAULT 0,
                verification_status TEXT NOT NULL DEFAULT 'unverified',
                retrieved_at TEXT NOT NULL,
                last_verified_at TEXT,
                notes TEXT NOT NULL DEFAULT '',
                UNIQUE(destination_id, attribute, value, source_url)
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_destination_knowledge_lookup
            ON destination_knowledge(destination_id, attribute, verification_status)
            """
        )
        conn.commit()
    finally:
        conn.close()


def save_web_evidence(
    destination_id: str,
    result: dict[str, Any],
    search_query: str = "",
    attribute: str = "web_evidence",
    db_path: str = DB_PATH,
) -> int | None:
    """Save one search result for an existing catalogue destination.

    New evidence always starts as unverified. Returns its row ID, or None if
    required fields are missing or the destination ID is not in the catalogue.
    """
    init_knowledge_store(db_path)
    destination_id = str(destination_id or "").strip()
    value = str(result.get("content", "") or "").strip()
    source_url = str(result.get("url", "") or "").strip()
    if not destination_id or not value or not source_url:
        return None

    conn = get_connection(db_path)
    try:
        exists = conn.execute(
            "SELECT 1 FROM destinations WHERE source_destination_id = ? LIMIT 1",
            (destination_id,),
        ).fetchone()
        if not exists:
            return None

        relevance = result.get("relevance_score", 0)
        try:
            relevance = max(0.0, min(float(relevance), 1.0))
        except (TypeError, ValueError):
            relevance = 0.0

        retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        conn.execute(
            """
            INSERT INTO destination_knowledge (
                destination_id, attribute, value, source_url, source_title,
                source_provider, search_query, relevance_score,
                confidence_score, verification_status, retrieved_at
            )
            VALUES (?, ?, ?, ?, ?, 'tavily', ?, ?, 0, 'unverified', ?)
            ON CONFLICT(destination_id, attribute, value, source_url)
            DO UPDATE SET
                source_title = excluded.source_title,
                search_query = excluded.search_query,
                relevance_score = excluded.relevance_score,
                retrieved_at = excluded.retrieved_at
            """,
            (
                destination_id,
                str(attribute or "web_evidence").strip()[:120],
                value[:5000],
                source_url[:2000],
                str(result.get("title", "") or "")[:500],
                str(search_query or "")[:1000],
                relevance,
                retrieved_at,
            ),
        )
        row = conn.execute(
            """
            SELECT id FROM destination_knowledge
            WHERE destination_id = ? AND attribute = ? AND value = ? AND source_url = ?
            """,
            (
                destination_id,
                str(attribute or "web_evidence").strip()[:120],
                value[:5000],
                source_url[:2000],
            ),
        ).fetchone()
        conn.commit()
        return int(row["id"]) if row else None
    finally:
        conn.close()


def get_destination_knowledge(
    destination_id: str,
    include_unverified: bool = True,
    limit: int = 20,
    db_path: str = DB_PATH,
) -> list[dict[str, Any]]:
    """Retrieve saved evidence, prioritizing verified records."""
    init_knowledge_store(db_path)
    conn = get_connection(db_path)
    try:
        sql = """
            SELECT * FROM destination_knowledge
            WHERE destination_id = ?
        """
        params: list[Any] = [str(destination_id or "").strip()]
        if not include_unverified:
            sql += " AND verification_status = 'verified'"
        sql += """
            ORDER BY
                CASE verification_status
                    WHEN 'verified' THEN 0
                    WHEN 'probable' THEN 1
                    WHEN 'unverified' THEN 2
                    ELSE 3
                END,
                relevance_score DESC,
                retrieved_at DESC
            LIMIT ?
        """
        params.append(max(1, min(int(limit), 100)))
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()
