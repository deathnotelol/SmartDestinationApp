#!/usr/bin/env python3
"""Find Wikimedia Commons image candidates for manual destination-image review.

This script does not automatically approve, download, or attach images. Search
matches and reuse licenses must be checked before a candidate is copied into
destination_images.csv or displayed in the application.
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


def clean_html(value: str) -> str:
    value = re.sub(r"<br\s*/?>", " ", value or "", flags=re.IGNORECASE)
    value = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def preliminary_license_status(license_name: str) -> str:
    """Conservatively flag common reusable licenses; always require file-page review."""
    normalized = re.sub(r"[^a-z0-9]+", " ", str(license_name).casefold()).strip()
    if any(term in normalized for term in ("non commercial", "noncommercial", " nc ")):
        return "license_needs_manual_review"
    if normalized.startswith("cc0") or "public domain" in normalized or normalized.startswith("pd "):
        return "candidate_license_check_passed"
    if re.match(r"^cc by(?: sa)?(?: |$)", normalized):
        return "candidate_license_check_passed"
    return "license_needs_manual_review"


def read_destinations(limit: int):
    with DESTINATIONS.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if limit > 0:
        rows = rows[:limit]
    return rows


MAX_RETRIES = 4


def commons_search(destination: dict, candidates_per_destination: int):
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": destination["destination_name"],
        "gsrnamespace": 6,
        "gsrlimit": candidates_per_destination,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 1200,
    }
    request = Request(
        f"{API_URL}?{urlencode(params)}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    # Wikimedia Commons may temporarily throttle bursts of requests. Retry
    # rate-limit and transient server responses with exponential backoff.
    for attempt in range(MAX_RETRIES + 1):
        try:
            with urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
            break
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt >= MAX_RETRIES:
                raise
            retry_after = exc.headers.get("Retry-After")
            try:
                wait_seconds = float(retry_after) if retry_after else 0
            except (TypeError, ValueError):
                wait_seconds = 0
            if wait_seconds <= 0:
                wait_seconds = min(5 * (2 ** attempt), 60)
            print(
                f"  Wikimedia API returned HTTP {exc.code}; "
                f"retrying in {wait_seconds:.1f}s "
                f"({attempt + 1}/{MAX_RETRIES})"
            )
            time.sleep(wait_seconds)

    pages = payload.get("query", {}).get("pages", {})
    results = []
    for page in pages.values():
        imageinfo = (page.get("imageinfo") or [{}])[0]
        metadata = imageinfo.get("extmetadata") or {}
        license_name = clean_html((metadata.get("LicenseShortName") or {}).get("value", ""))
        license_url = clean_html((metadata.get("LicenseUrl") or {}).get("value", ""))
        artist = clean_html((metadata.get("Artist") or {}).get("value", ""))
        credit = clean_html((metadata.get("Credit") or {}).get("value", ""))
        description = clean_html((metadata.get("ImageDescription") or {}).get("value", ""))
        results.append({
            "destination_id": destination.get("destination_id", ""),
            "destination_name": destination.get("destination_name", ""),
            "state_region": destination.get("state_region", ""),
            "town_or_area": destination.get("town_or_area", ""),
            "commons_file_title": page.get("title", ""),
            "file_page_url": f"https://commons.wikimedia.org/wiki/{page.get('title', '').replace(' ', '_')}",
            "image_url": imageinfo.get("thumburl") or imageinfo.get("url", ""),
            "license": license_name,
            "license_url": license_url,
            "photographer_or_author": artist,
            "credit": credit,
            "image_description": description,
            "candidate_status": "needs_manual_relevance_review",
            "license_status": preliminary_license_status(license_name),
            "approved_for_app": "0",
        })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=30, help="Number of destinations to search; 0 means all")
    parser.add_argument("--candidates-per-destination", type=int, default=5)
    parser.add_argument(
        "--delay", type=float, default=1.5,
        help="Pause between Commons API requests (default: 1.5 seconds)",
    )
    args = parser.parse_args()

    destinations = read_destinations(args.limit)
    fields = [
        "destination_id", "destination_name", "state_region", "town_or_area",
        "commons_file_title", "file_page_url", "image_url", "license",
        "license_url", "photographer_or_author", "credit", "image_description",
        "candidate_status", "license_status", "approved_for_app",
    ]
    rows = []
    errors = []
    for index, destination in enumerate(destinations, 1):
        try:
            found = commons_search(destination, args.candidates_per_destination)
            rows.extend(found)
            print(f"[{index}/{len(destinations)}] {destination.get('destination_name')}: {len(found)} candidate(s)")
        except Exception as exc:  # keep the batch moving if one API query fails
            errors.append((destination.get("destination_id", ""), str(exc)))
            print(f"[{index}/{len(destinations)}] {destination.get('destination_name')}: ERROR {exc}")
        if args.delay > 0:
            time.sleep(args.delay)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    print("\nIMAGE CANDIDATE SEARCH COMPLETE")
    print(f"Destinations searched: {len(destinations)}")
    print(f"Image candidates: {len(rows)}")
    print(f"Destinations with API errors: {len(errors)}")
    print(f"Output: {OUTPUT.relative_to(ROOT)}")
    print("IMPORTANT: Candidates are not approved images. Manually inspect relevance, license terms, attribution and reuse conditions before app use.")
    if errors:
        print("Review API errors for destinations: " + ", ".join(destination_id for destination_id, _ in errors))


if __name__ == "__main__":
    main()
