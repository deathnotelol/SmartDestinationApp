#!/usr/bin/env python3
"""Classify destination-image candidates by attraction type and locality."""
from __future__ import annotations
import argparse, csv, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
CANDIDATES = ROOT / "data" / "supporting" / "destination_image_candidates.csv"
OUTPUT = ROOT / "data" / "supporting" / "destination_image_review.csv"

TYPE_GROUPS = {
    "pagoda": {"pagoda", "paya", "zedi", "stupa"},
    "temple": {"temple", "buddha", "shrine"},
    "beach": {"beach", "coast", "coastal", "seaside", "shore"},
    "lake": {"lake", "lakeside", "reservoir"},
    "waterfall": {"waterfall", "waterfalls", "falls", "cascade"},
    "mountain": {"mountain", "mount", "peak", "hill", "hills"},
    "island": {"island", "islands"},
    "cave": {"cave", "caves", "cavern"},
    "market": {"market", "bazaar"},
    "museum": {"museum", "gallery"},
    "palace": {"palace", "fort", "castle"},
    "monastery": {"monastery", "monastic", "abbey"},
    "park": {"park", "garden", "gardens"},
    "wildlife": {"wildlife", "sanctuary", "national", "forest"},
    "river": {"river", "riverside"},
    "bridge": {"bridge", "bridges"},
    "cemetery": {"cemetery", "graveyard", "memorial"},
    "pagoda": {"pagoda", "paya", "zedi", "stupa"},
}
STOP = {"the", "and", "for", "with", "from", "myanmar", "burma", "yangon"}

def words(value: str) -> set[str]:
    return {x for x in re.findall(r"[a-z0-9]+", (value or "").casefold()) if len(x) > 2 and x not in STOP}

def type_terms(row: dict[str, str]) -> set[str]:
    raw = (row.get("attraction_type") or "").strip() or (row.get("category") or "")
    tokens = words(raw)
    terms = set(tokens)
    for key, group in TYPE_GROUPS.items():
        if key in tokens or group & tokens:
            terms.update(group)
    # Handle compound catalogue types such as "Lake and park" and "Pagoda".
    return terms

def read(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(CANDIDATES))
    parser.add_argument("--output", default=str(OUTPUT))
    args = parser.parse_args()
    destinations = read(DESTINATIONS)
    candidates = read(Path(args.input))
    area_lookup = {r.get("destination_id", ""): r.get("town_or_area", "") for r in destinations}
    audited = []
    for row in candidates:
        target = {"attraction_type": row.get("attraction_type", ""), "category": row.get("category", "")}
        expected = type_terms(target)
        # Use the Commons file title as the primary evidence. Descriptions can
        # mention unrelated nearby attractions and caused false positives
        # (for example, a prison photo whose description mentions a pagoda).
        title_text = row.get("commons_file_title", "")
        title_words = words(title_text)
        description_words = words(row.get("image_description", ""))
        type_match = bool(expected & title_words)
        description_type_match = bool(expected & description_words)
        name_tokens = words(row.get("destination_name", ""))
        name_score = len(name_tokens & title_words) / max(len(name_tokens), 1)
        area_tokens = words(row.get("town_or_area", ""))
        area_match = bool(area_tokens and area_tokens & title_words)
        row["destination_name_match_score"] = f"{name_score:.2f}"
        row["attraction_type_match"] = "1" if type_match else "0"
        row["description_type_match"] = "1" if description_type_match else "0"
        row["town_or_area_text_match"] = "1" if area_match else "0"
        row["relevance_triage_status"] = (
            "type_and_area_match" if type_match and area_match else
            "type_match" if type_match else
            "name_match" if name_score >= 0.35 else
            "no_match"
        )
        row["relevance_triage_reason"] = (
            "Commons file title names the same attraction type; exact landmark name is not required."
            if type_match else
            "Destination-name text appears in the file title; attraction type is not confirmed."
            if name_score >= 0.35 else
            "No clear attraction-type or destination-name match in the file title."
        )
        row["approved_for_app"] = "0"
        audited.append(row)
    fields = list(audited[0].keys()) if audited else []
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(audited)
    counts = {}
    for row in audited:
        s = row["relevance_triage_status"]; counts[s] = counts.get(s, 0) + 1
    print("DESTINATION IMAGE TYPE AUDIT")
    print(f"Candidates checked: {len(audited)}")
    for key, count in sorted(counts.items()): print(f"{key}: {count}")
    print(f"Review CSV: {out}")

if __name__ == "__main__":
    main()
