#!/usr/bin/env python3
"""Collect Wikimedia Commons image candidates for all Myanmar destinations.

Searches the exact destination first, then falls back to the destination's
attraction type in its town/area and in Myanmar. Candidate metadata is retained
for attribution; the app manifest is built separately.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
OUTPUT = ROOT / "data" / "supporting" / "destination_image_candidates.csv"
API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "SmartDestinationAppAcademicImageResearch/1.0 (educational project)"
MAX_RETRIES = 4

def clean_html(value: str) -> str:
    value = re.sub(r"<br\s*/?>", " ", value or "", flags=re.IGNORECASE)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()

def preliminary_license_status(license_name: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", str(license_name).casefold()).strip()
    if any(term in normalized for term in ("non commercial", "noncommercial", " nc ")):
        return "license_needs_manual_review"
    if normalized.startswith("cc0") or "public domain" in normalized or normalized.startswith("pd "):
        return "candidate_license_check_passed"
    if re.match(r"^cc by(?: sa)?(?: |$)", normalized):
        return "candidate_license_check_passed"
    return "license_needs_manual_review"

def read_destinations(start_index: int, limit: int):
    with DESTINATIONS.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    start = start_index - 1
    return rows[start:] if limit == 0 else rows[start : start + limit]

def search_queries(destination: dict[str, str]) -> list[tuple[str, str]]:
    name = (destination.get("destination_name") or "").strip()
    area = (destination.get("town_or_area") or "").strip()
    attraction_type = (destination.get("attraction_type") or "").strip()
    category = (destination.get("category") or "").strip()
    # A short type-based fallback is intentional: the requested goal is a
    # representative photo of the right kind of place, not an exact landmark.
    queries = [
        (name, "destination_name"),
        (f"{area} {attraction_type} Myanmar", "area_and_type"),
        (f"{attraction_type} {category} Myanmar", "type_in_myanmar"),
        (f"{category} tourist attraction Myanmar", "category_in_myanmar"),
    ]
    output, seen = [], set()
    for query, mode in queries:
        query = " ".join(query.split()).strip()[:200]
        if query and query.casefold() not in seen:
            output.append((query, mode))
            seen.add(query.casefold())
    return output

def commons_search(destination: dict[str, str], candidates_per_destination: int):
    last_error = None
    fallback_results = []
    attraction_type = (destination.get("attraction_type") or "").casefold()
    type_groups = {
        "pagoda": {"pagoda", "paya", "zedi", "stupa"},
        "temple": {"temple", "buddha", "shrine"},
        "beach": {"beach", "coast", "coastal", "seaside", "shore"},
        "lake": {"lake", "lakeside", "reservoir"},
        "waterfall": {"waterfall", "waterfalls", "falls", "cascade"},
        "mountain": {"mountain", "mount", "peak", "hill"},
        "island": {"island", "islands"},
        "market": {"market", "bazaar"},
        "museum": {"museum", "gallery"},
        "palace": {"palace", "fort", "castle"},
        "monastery": {"monastery", "monastic", "abbey"},
        "park": {"park", "garden", "gardens"},
        "cave": {"cave", "cavern"},
        "river": {"river", "riverside"},
        "bridge": {"bridge", "bridges"},
    }
    expected = set(re.findall(r"[a-z]+", attraction_type))
    for key, synonyms in type_groups.items():
        if key in expected or synonyms & expected:
            expected.update(synonyms)
    for query, mode in search_queries(destination):
        params = {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": query, "gsrnamespace": 6,
            "gsrlimit": candidates_per_destination, "prop": "imageinfo",
            "iiprop": "url|extmetadata", "iiurlwidth": 1200,
        }
        request = Request(
            f"{API_URL}?{urlencode(params)}",
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        payload = None
        for attempt in range(MAX_RETRIES + 1):
            try:
                with urlopen(request, timeout=30) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                break
            except HTTPError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt >= MAX_RETRIES:
                    last_error = exc
                    break
                retry_after = exc.headers.get("Retry-After")
                try:
                    wait_seconds = float(retry_after) if retry_after else 0
                except (TypeError, ValueError):
                    wait_seconds = 0
                if wait_seconds <= 0:
                    wait_seconds = min(5 * (2 ** attempt), 60)
                print(f"  Wikimedia HTTP {exc.code}; retrying in {wait_seconds:.1f}s")
                time.sleep(wait_seconds)
        if payload is None:
            if last_error:
                raise last_error
            continue
        pages = payload.get("query", {}).get("pages", {})
        if not pages:
            continue
        results = []
        for page in pages.values():
            info = (page.get("imageinfo") or [{}])[0]
            meta = info.get("extmetadata") or {}
            license_name = clean_html((meta.get("LicenseShortName") or {}).get("value", ""))
            license_url = clean_html((meta.get("LicenseUrl") or {}).get("value", ""))
            artist = clean_html((meta.get("Artist") or {}).get("value", ""))
            credit = clean_html((meta.get("Credit") or {}).get("value", ""))
            description = clean_html((meta.get("ImageDescription") or {}).get("value", ""))
            results.append({
                "source_provider": "Wikimedia Commons",
                "destination_id": destination.get("destination_id", ""),
                "destination_name": destination.get("destination_name", ""),
                "state_region": destination.get("state_region", ""),
                "town_or_area": destination.get("town_or_area", ""),
                "attraction_type": destination.get("attraction_type", ""),
                "category": destination.get("category", ""),
                "search_query": query,
                "search_mode": mode,
                "commons_file_title": page.get("title", ""),
                "file_page_url": f"https://commons.wikimedia.org/wiki/{page.get('title', '').replace(' ', '_')}",
                "image_url": info.get("thumburl") or info.get("url", ""),
                "license": license_name, "license_url": license_url,
                "photographer_or_author": artist, "credit": credit,
                "image_description": description,
                "candidate_status": "needs_category_match_check",
                "license_status": preliminary_license_status(license_name),
                "approved_for_app": "0",
            })
        if results:
            if not fallback_results:
                fallback_results = results
            if not expected or any(
                expected & set(re.findall(r"[a-z]+", (r["commons_file_title"] + " " + r["image_description"]).casefold()))
                for r in results
            ):
                return results
    return fallback_results

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-index", type=int, default=1)
    parser.add_argument("--limit", type=int, default=0, help="Number of destinations; 0 means all remaining (default)")
    parser.add_argument("--candidates-per-destination", type=int, default=5)
    parser.add_argument("--delay", type=float, default=2.0)
    args = parser.parse_args()
    if args.start_index < 1 or args.limit < 0 or args.candidates_per_destination < 1:
        parser.error("Invalid start index, limit, or candidates-per-destination")
    destinations = read_destinations(args.start_index, args.limit)
    fields = [
        "source_provider", "destination_id", "destination_name", "state_region", "town_or_area",
        "attraction_type", "category", "search_query", "search_mode",
        "commons_file_title", "file_page_url", "image_url", "license", "license_url",
        "photographer_or_author", "credit", "image_description",
        "candidate_status", "license_status", "approved_for_app",
    ]
    rows, errors, successful_ids = [], [], set()
    for index, destination in enumerate(destinations, args.start_index):
        did = destination.get("destination_id", "")
        try:
            found = commons_search(destination, args.candidates_per_destination)
            rows.extend(found)
            successful_ids.add(did)
            print(f"[{index}/1000] {destination.get('destination_name')}: {len(found)} candidate(s)")
        except Exception as exc:
            errors.append((did, str(exc)))
            print(f"[{index}] {destination.get('destination_name')}: ERROR {exc}")
        if args.delay > 0:
            time.sleep(args.delay)

    existing = []
    if OUTPUT.exists():
        with OUTPUT.open("r", encoding="utf-8-sig", newline="") as handle:
            existing = list(csv.DictReader(handle))
    merged = [r for r in existing if r.get("destination_id", "") not in successful_ids]
    merged.extend(rows)
    seen, unique = set(), []
    for row in merged:
        key = (row.get("destination_id", ""), row.get("commons_file_title", ""))
        if key not in seen:
            seen.add(key)
            unique.append(row)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(unique)
    print("\nIMAGE SEARCH COMPLETE")
    print(f"Destinations searched: {len(destinations)}")
    print(f"New candidates: {len(rows)}")
    print(f"Total candidate rows: {len(unique)}")
    print(f"API errors: {len(errors)}")
    print(f"Output: {OUTPUT.relative_to(ROOT)}")
    print("Search uses exact destination names first, then broad attraction-type fallbacks.")
    if errors:
        print("Retry failed IDs in a later batch: " + ", ".join(x[0] for x in errors))

if __name__ == "__main__":
    main()
