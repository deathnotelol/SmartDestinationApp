"""Read-only geographic coordinate screening for the Myanmar destination CSV.

Run from the repository root:
    python scripts/audit_geographic_coordinates.py

The script does not change the CSV or SQLite database. It writes a review CSV
under reports/ so suspicious coordinates can be checked before any correction.
The Naypyidaw box is a screening heuristic, not proof that a coordinate is wrong.
"""
import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSV_PATH = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
REPORT_DIR = ROOT / "reports"
REVIEW_PATH = REPORT_DIR / "geographic_coordinate_review.csv"

# Broad screening bounds only; these are not a substitute for geocoding.
MYANMAR_BOUNDS = {"lat_min": 9.0, "lat_max": 29.0, "lon_min": 92.0, "lon_max": 102.5}
# Tight Naypyidaw-area box identified during the Phase 1 geographic audit.
NAYPYIDAW_BOX = {"lat_min": 19.61, "lat_max": 19.91, "lon_min": 95.93, "lon_max": 96.23}


def as_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def inside_box(lat, lon, box):
    return (
        lat is not None and lon is not None
        and box["lat_min"] <= lat <= box["lat_max"]
        and box["lon_min"] <= lon <= box["lon_max"]
    )


def main():
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"CSV not found: {CSV_PATH}")

    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))

    duplicate_coordinates = defaultdict(list)
    flagged = []
    missing_coordinates = []
    outside_myanmar_bounds = []
    naypyidaw_cluster_count = 0
    expanded_cluster_count = 0

    for row in rows:
        destination_id = (row.get("destination_id") or "").strip()
        lat = as_float(row.get("latitude"))
        lon = as_float(row.get("longitude"))
        if lat is None or lon is None:
            missing_coordinates.append(destination_id)
            reason = "MISSING_OR_INVALID_COORDINATE"
        else:
            duplicate_coordinates[(lat, lon)].append(destination_id)
            if not inside_box(lat, lon, MYANMAR_BOUNDS):
                outside_myanmar_bounds.append(destination_id)
                reason = "OUTSIDE_BROAD_MYANMAR_SCREENING_BOUNDS"
            elif inside_box(lat, lon, NAYPYIDAW_BOX):
                naypyidaw_cluster_count += 1
                if (row.get("source_group") or "").strip() == "expanded_regional_catalog":
                    expanded_cluster_count += 1

                region = (row.get("state_region") or "").strip().casefold()
                township = (row.get("town_or_area") or "").strip().casefold()
                known_naypyidaw_areas = {
                    "naypyidaw", "pyinmana", "lewe", "tatkon",
                }
                is_naypyidaw_record = (
                    "naypyidaw" in region
                    or township in known_naypyidaw_areas
                )
                reason = (
                    "" if is_naypyidaw_record
                    else "INSIDE_NAYPYIDAW_CLUSTER_BUT_LABELLED_AS_ANOTHER_AREA"
                )
            else:
                reason = ""

        if reason:
            flagged.append({
                "destination_id": destination_id,
                "destination_name": row.get("destination_name", ""),
                "state_region": row.get("state_region", ""),
                "town_or_area": row.get("town_or_area", ""),
                "source_group": row.get("source_group", ""),
                "latitude": row.get("latitude", ""),
                "longitude": row.get("longitude", ""),
                "review_status": "NEEDS_MANUAL_VERIFICATION",
                "flag_reason": reason,
            })

    duplicate_groups = [
        {"latitude": lat, "longitude": lon, "destination_ids": ids}
        for (lat, lon), ids in duplicate_coordinates.items()
        if len(ids) > 1
    ]
    duplicate_groups.sort(key=lambda item: (-len(item["destination_ids"]), item["latitude"], item["longitude"]))

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "destination_id", "destination_name", "state_region", "town_or_area",
        "source_group", "latitude", "longitude", "review_status", "flag_reason",
    ]
    with REVIEW_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(flagged)

    result = {
        "csv_path": str(CSV_PATH.relative_to(ROOT)),
        "total_records": len(rows),
        "records_with_valid_numeric_coordinates": len(rows) - len(missing_coordinates),
        "missing_or_invalid_coordinate_count": len(missing_coordinates),
        "outside_broad_myanmar_bounds_count": len(outside_myanmar_bounds),
        "inside_naypyidaw_screening_box_all_sources": naypyidaw_cluster_count,
        "inside_naypyidaw_screening_box_expanded_regional_catalog": expanded_cluster_count,
        "suspicious_naypyidaw_cluster_count": sum(
            1 for item in flagged
            if item["flag_reason"] == "INSIDE_NAYPYIDAW_CLUSTER_BUT_LABELLED_AS_ANOTHER_AREA"
        ),
        "duplicate_exact_coordinate_group_count": len(duplicate_groups),
        "records_in_duplicate_exact_coordinate_groups": sum(len(x["destination_ids"]) for x in duplicate_groups),
        "flagged_review_record_count": len(flagged),
        "review_csv": str(REVIEW_PATH.relative_to(ROOT)),
        "duplicate_coordinate_groups": duplicate_groups,
        "read_only_source_audit": True,
        "warning": "Flags identify records for review; they do not establish replacement coordinates. Repeated coordinates are expected where multiple destinations use the same approximate township-center proxy.",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
