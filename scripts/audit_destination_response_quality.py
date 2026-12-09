"""
Regression checks for destination detail and recommendation response formatting.

Run after importing the current CSV into SQLite:
    python scripts/audit_destination_response_quality.py

These checks verify display consistency only; they do not certify the factual
accuracy of generated catalogue enrichment.
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.database import get_all_destinations
from src.ai_assistant import _format_destination, _format_recommendations


def clean(value):
    return str(value or "").strip()


def main():
    destinations = get_all_destinations()
    if destinations is None or destinations.empty:
        raise ValueError("Destination database is empty. Import the CSV first.")

    id_column = (
        "source_destination_id"
        if "source_destination_id" in destinations.columns
        else "destination_id"
    )
    if id_column not in destinations.columns:
        raise ValueError("Database is missing the source destination ID column.")

    bagan_rows = destinations[
        destinations[id_column].fillna("").astype(str).str.strip().eq("MM019")
    ]
    if bagan_rows.empty:
        raise ValueError(
            "Bagan Archaeological Zone (MM019) was not found. "
            "Import the current destination CSV first."
        )

    bagan = bagan_rows.iloc[0].to_dict()
    detail = _format_destination(bagan, "my")

    checks = {
        "Bagan duration uses the CSV range (1-3 days)": "1-3 days" in detail,
        "generated catalogue boilerplate is hidden": "is catalogued as" not in detail,
        "generic cultural activity prose is hidden": "Learn about local customs" not in detail,
        "source activity tags remain visible": "Cultural experience;Local crafts;Photography" in detail,
        "structured attraction type is retained": "Archaeological site attraction in Bagan" in detail,
    }

    # Check that recommendation cards do not repeat the same generated
    # catalogue sentence and use concise catalogue activity tags.
    sample = destinations.head(5).copy()
    recommendations = _format_recommendations(
        sample,
        "Regression test recommendations",
        "en",
    )
    checks["recommendation output hides catalogue boilerplate"] = (
        "is catalogued as" not in recommendations
    )

    for label, passed in checks.items():
        print(f"[{'PASS' if passed else 'FAIL'}] {label}")

    passed_count = sum(checks.values())
    failed_count = len(checks) - passed_count
    print(f"\nPassed: {passed_count}/{len(checks)}")
    if failed_count:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
