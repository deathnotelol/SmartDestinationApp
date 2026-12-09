import sqlite3
import pandas as pd
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DB_PATH = BASE_DIR / "database" / "travel_project.db"

CSV_PATH = (
    BASE_DIR
    / "data"
    / "myanmar_1000_tourist_destinations_enriched.csv"
)

print("=" * 60)
print("PHASE 1 - DATABASE & DATASET INSPECTION")
print("=" * 60)

# 1. Inspect CSV
print("\n[1] CSV DATASET")

df = pd.read_csv(CSV_PATH)

print("Shape:", df.shape)
print("\nColumns:")
for col in df.columns:
    print("-", col)

print("\nFirst 3 rows:")
print(df.head(3).to_string())

print("\nDuplicate destination IDs:")
if "destination_id" in df.columns:
    print(df["destination_id"].duplicated().sum())

# 2. Inspect SQLite
print("\n" + "=" * 60)
print("[2] SQLITE DATABASE")
print("=" * 60)

conn = sqlite3.connect(DB_PATH)

tables = pd.read_sql_query(
    """
    SELECT name
    FROM sqlite_master
    WHERE type='table'
    ORDER BY name
    """,
    conn
)

print("\nTables:")
print(tables.to_string(index=False))

for table in tables["name"]:
    print(f"\n--- Table: {table} ---")

    schema = conn.execute(
        f"PRAGMA table_info('{table}')"
    ).fetchall()

    print("Columns:")
    for column in schema:
        print("-", column[1], "|", column[2])

    count = conn.execute(
        f'SELECT COUNT(*) FROM "{table}"'
    ).fetchone()[0]

    print("Total records:", count)

conn.close()

print("\nInspection completed.")