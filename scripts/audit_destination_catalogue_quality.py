"""
Audit the complete 1,000-row destination catalogue for provenance and content quality.

This is a review report, not a claim that all destination facts have been independently
verified. It highlights generated/template content and records requiring source review.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
REPORT_DIR = ROOT / "reports"


def clean(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip()


def main() -> None:
    df = pd.read_csv(CSV_PATH, dtype=str).fillna("")
    required = {
        "destination_id", "destination_name", "state_region", "town_or_area",
        "category", "popularity_level", "description", "activity_details",
        "data_confidence", "source_group", "enrichment_method",
        "latitude", "longitude",
    }
    missing_columns = sorted(required - set(df.columns))
    if missing_columns:
        raise SystemExit(f"Missing required columns: {missing_columns}")

    ids = clean(df["destination_id"])
    duplicates = ids[ids.duplicated(keep=False)]
    if duplicates.any():
        raise SystemExit(f"Duplicate destination IDs: {sorted(duplicates.unique())[:20]}")

    activity = clean(df["activity_details"])
    experience = clean(df.get("experience_profile", pd.Series("", index=df.index)))
    enrichment_method = clean(df["enrichment_method"])
    source_group = clean(df["source_group"])
    confidence = clean(df["data_confidence"])
    quality_note = clean(df.get("data_quality_note", pd.Series("", index=df.index)))
    name = clean(df["destination_name"])

    # These patterns are review flags, not automatic proof that a place is fake.
    generated_name_patterns = [
        r"^.+ (?:Shwezigon Pagoda|Myoma Central Market|Heritage Monastery|Hilltop Viewpoint)$",
    ]
    generated_name = pd.Series(False, index=df.index)
    for pattern in generated_name_patterns:
        generated_name |= name.str.contains(pattern, case=False, regex=True, na=False)

    template_counts = Counter(activity.tolist())
    repeated_activity = activity.map(lambda value: template_counts[value] >= 10)
    generic_experience = experience.str.contains(
        r"is catalogued as|recorded setting is|catalogue associates it with",
        case=False, regex=True, na=False,
    )
    rule_based = enrichment_method.str.contains(
        r"rule-based|regional baseline|generated",
        case=False, regex=True, na=False,
    )
    source_backed = enrichment_method.str.contains(
        r"source-backed",
        case=False, regex=True, na=False,
    )
    approximate_coordinate_proxy = quality_note.str.contains(
        r"coordinates are approximate township/locality-centre proxies",
        case=False, regex=True, na=False,
    )
    unverified_data_confidence = confidence.str.contains(
        r"approximate|proxy|not verified|not independently verified|baseline",
        case=False, regex=True, na=False,
    )

    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")
    invalid_coordinates = lat.isna() | lon.isna()
    outside_myanmar = (
        lat.notna() & lon.notna()
        & (~lat.between(9.0, 29.0) | ~lon.between(92.0, 102.0))
    )

    required_text = [
        "destination_name", "state_region", "town_or_area", "category",
        "description", "activity_details", "data_confidence", "source_group",
    ]
    blank_counts = {
        column: int(clean(df[column]).eq("").sum())
        for column in required_text
    }

    mandalay = df[clean(df["state_region"]).str.casefold().eq("mandalay region")]
    summary = {
        "total_records": int(len(df)),
        "column_count": int(len(df.columns)),
        "unique_destination_ids": int(ids.nunique()),
        "region_distribution": clean(df["state_region"]).value_counts().to_dict(),
        "category_distribution": clean(df["category"]).value_counts().to_dict(),
        "popularity_distribution": clean(df["popularity_level"]).value_counts().to_dict(),
        "source_group_distribution": source_group.value_counts().to_dict(),
        "data_confidence_distribution": confidence.value_counts().to_dict(),
        "mandalay_region_records": int(len(mandalay)),
        "blank_required_fields": blank_counts,
        "invalid_coordinates": int(invalid_coordinates.sum()),
        "outside_myanmar_coordinate_bounds": int(outside_myanmar.sum()),
        "approximate_coordinate_proxy_records": int(approximate_coordinate_proxy.sum()),
        "records_with_unverified_data_confidence": int(unverified_data_confidence.sum()),
        "rule_based_or_generated_enrichment_records": int(rule_based.sum()),
        "source_backed_descriptive_records": int(source_backed.sum()),
        "generic_experience_profile_records": int(generic_experience.sum()),
        "repeated_activity_template_records": int(repeated_activity.sum()),
        "repeated_activity_template_count": int(sum(n >= 10 for n in template_counts.values())),
        "generated_name_pattern_review_records": int(generated_name.sum()),
        "activity_detail_unique_values": int(activity.nunique()),
        "experience_profile_unique_values": int(experience.nunique()),
        "interpretation": (
            "Counts identify records needing review. They do not independently establish "
            "whether a destination exists or whether a fact is correct."
        ),
    }

    review_mask = (
        rule_based | generic_experience | repeated_activity
        | generated_name | unverified_data_confidence | approximate_coordinate_proxy
    )
    review_columns = [
        column for column in [
            "destination_id", "destination_name", "state_region", "town_or_area",
            "category", "popularity_level", "source_group", "data_confidence",
            "enrichment_method", "enrichment_confidence", "description",
            "activity_tags", "activity_details", "latitude", "longitude",
            "source_note", "data_quality_note",
        ] if column in df.columns
    ]

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "destination_catalogue_quality_audit.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    df.loc[review_mask, review_columns].to_csv(
        REPORT_DIR / "destination_catalogue_review.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print("DESTINATION CATALOGUE QUALITY AUDIT")
    print("=" * 64)
    for key, value in summary.items():
        print(f"{key}: {value}")
    print(f"Review rows written: {int(review_mask.sum())}")
    print(f"JSON report: {REPORT_DIR / 'destination_catalogue_quality_audit.json'}")
    print(f"CSV review: {REPORT_DIR / 'destination_catalogue_review.csv'}")

    if len(df) < 1000:
        raise SystemExit(f"Expected at least 1,000 records, found {len(df)}")
    if ids.nunique() != len(df):
        raise SystemExit("Destination IDs are not unique")
    if any(blank_counts.values()):
        raise SystemExit(f"Required catalogue fields are blank: {blank_counts}")
    if invalid_coordinates.any() or outside_myanmar.any():
        raise SystemExit("Invalid or out-of-country coordinates detected")


if __name__ == "__main__":
    main()
