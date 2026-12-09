"""Conservative geographic mapping audit for the five pilot areas.

Maps only exact town_or_area aliases plus expected state/region. It never
infers a township or official PCode from coordinates and never edits source CSV.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
REPORT_DIR = ROOT / "reports"

PILOT_ALIASES = {
    "MM-CITY-YGN": {"yangon", "yangon city", "ရန်ကုန်", "ရန်ကုန်မြို့"},
    "MM-CITY-MDY": {"mandalay", "mandalay city", "မန္တလေး", "မန္တလေးမြို့"},
    "MM-AREA-BAGAN": {"bagan", "bagan (nyaung-u)", "ပုဂံ", "ပုဂံဒေသ"},
    "MM-CITY-NPT": {"naypyidaw", "nay pyi taw", "naypyidaw city", "နေပြည်တော်", "နေပြည်တော်မြို့"},
    "MM-CITY-TGI": {"taunggyi", "taunggyi area", "taunggyi city", "တောင်ကြီး", "တောင်ကြီးမြို့"},
}
EXPECTED_REGIONS = {
    "MM-CITY-YGN": {"yangon region"},
    "MM-CITY-MDY": {"mandalay region"},
    "MM-AREA-BAGAN": {"mandalay region"},
    "MM-CITY-NPT": {"naypyidaw union territory", "nay pyi taw union territory"},
    "MM-CITY-TGI": {"shan state"},
}


def norm(value: object) -> str:
    text = unicodedata.normalize("NFC", str(value or "")).casefold().strip()
    return re.sub(r"\s+", " ", text)


def main() -> int:
    if not CSV_PATH.exists():
        raise SystemExit(f"Destination CSV not found: {CSV_PATH}")
    df = pd.read_csv(CSV_PATH, dtype=str, encoding="utf-8-sig").fillna("")
    required = {"destination_id", "destination_name", "state_region", "town_or_area"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise SystemExit(f"Missing required columns: {missing}")
    if df["destination_id"].duplicated().any():
        raise SystemExit("Duplicate destination_id values found")

    reverse = {}
    for geo_id, aliases in PILOT_ALIASES.items():
        for alias in aliases:
            reverse[norm(alias)] = geo_id

    rows = []
    for _, record in df.iterrows():
        area = norm(record["town_or_area"])
        region = norm(record["state_region"])
        geo_id = reverse.get(area, "")
        status = "unmatched"
        reason = "No exact pilot area alias; do not infer from region alone"
        if geo_id:
            if region in EXPECTED_REGIONS[geo_id]:
                status = "matched_pilot_area"
                reason = "Exact town_or_area alias and expected state_region agree"
            else:
                status = "region_area_mismatch"
                reason = f"Area alias resolved to {geo_id}, but state_region was {record['state_region']!r}"
                geo_id = ""
        rows.append({
            "destination_id": record["destination_id"],
            "destination_name": record["destination_name"],
            "state_region": record["state_region"],
            "town_or_area": record["town_or_area"],
            "geo_id": geo_id,
            "mapping_status": status,
            "mapping_reason": reason,
        })

    audit = pd.DataFrame(rows)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    audit.to_csv(REPORT_DIR / "geographic_mapping_audit.csv", index=False, encoding="utf-8-sig")
    audit[audit["mapping_status"] != "matched_pilot_area"].to_csv(
        REPORT_DIR / "geographic_unmatched_records.csv", index=False, encoding="utf-8-sig"
    )
    summary = {
        "total_records": int(len(audit)),
        "matched_pilot_area": int((audit["mapping_status"] == "matched_pilot_area").sum()),
        "unmatched": int((audit["mapping_status"] == "unmatched").sum()),
        "region_area_mismatch": int((audit["mapping_status"] == "region_area_mismatch").sum()),
        "pilot_areas": sorted(PILOT_ALIASES),
        "mapping_policy": "Exact town_or_area alias + expected state_region; no township or PCode inference",
        "source_dataset_modified": False,
    }
    (REPORT_DIR / "geographic_mapping_audit.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("GEOGRAPHIC MAPPING AUDIT")
    print("=" * 60)
    for key, value in summary.items():
        print(f"{key}: {value}")
    print(f"Audit CSV: {REPORT_DIR / 'geographic_mapping_audit.csv'}")
    print(f"Unmatched CSV: {REPORT_DIR / 'geographic_unmatched_records.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
