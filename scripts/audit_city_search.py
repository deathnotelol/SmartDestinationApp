"""Audit city-scoped destination recommendations against the SQLite catalogue."""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ai_assistant import _detect_region, _filter_recommendation_candidates
from src.database import get_all_destinations


def main() -> int:
    df = get_all_destinations()
    if df.empty:
        print("ERROR: destination database is empty; run python src/import_dataset.py")
        return 2

    checks = {
        "မန္တလေးမြို့ပေါ်က နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ": ({"Mandalay"}, "Mandalay Region"),
        "မန္တလေးမှာ နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ": ({"Mandalay"}, "Mandalay Region"),
        "မန္တလေးက နာမည်ကြီးတဲ့နေရာတွေ ပြပေးပါ": ({"Mandalay"}, "Mandalay Region"),
        "Show famous places in Mandalay city": ({"Mandalay"}, "Mandalay Region"),
        "နေပြည်တော်မြို့က နာမည်ကြီးနေရာတွေ": ({"Naypyidaw"}, "Naypyidaw Union Territory"),
        "နေပြည်တော်မှာ နာမည်ကြီးတဲ့နေရာတွေ": ({"Naypyidaw"}, "Naypyidaw Union Territory"),
        "Famous places in Taunggyi": ({"Taunggyi", "Taunggyi area"}, "Shan State"),
        "တောင်ကြီးမှာ နာမည်ကြီးတဲ့နေရာတွေ": ({"Taunggyi", "Taunggyi area"}, "Shan State"),
        "ပုဂံက နာမည်ကြီးနေရာတွေ": ({"Bagan", "Bagan (Nyaung-U)", "Nyaung-U"}, "Mandalay Region"),
        "Famous places in Bagan": ({"Bagan", "Bagan (Nyaung-U)", "Nyaung-U"}, "Mandalay Region"),
    }
    failed = 0
    area_col = "town_or_area"
    if area_col not in df.columns:
        print("ERROR: town_or_area is missing; re-import the enriched CSV.")
        return 2

    for query, (allowed, expected_region) in checks.items():
        results = _filter_recommendation_candidates(df, query)
        areas = set(results[area_col].fillna("").astype(str).str.strip())
        bad = sorted(area for area in areas if area not in allowed)
        detected_region = _detect_region(df, query)
        region_ok = detected_region.casefold() == expected_region.casefold()
        ok = bool(len(results)) and not bad and region_ok
        print(
            f"{'PASS' if ok else 'FAIL'} | {query} | rows={len(results)} "
            f"| areas={sorted(areas)[:8]} | region={detected_region}"
        )
        if not ok:
            failed += 1

    print(f"\nCity scope checks: {len(checks) - failed}/{len(checks)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
