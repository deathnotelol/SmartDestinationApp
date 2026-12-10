#!/usr/bin/env python3
"""Collect openly licensed destination-photo candidates from the Openverse API.

Openverse indexes multiple providers (including Flickr and Wikimedia). This
script stores source/creator/license metadata and never claims visual approval.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
MANIFEST = ROOT / "data" / "supporting" / "destination_images.csv"
OUTPUT = ROOT / "data" / "supporting" / "destination_image_candidates.csv"
API_URL = "https://api.openverse.org/v1/images/"
USER_AGENT = "SmartDestinationAppAcademicImageResearch/1.0 (educational project)"
FIELDS = [
    "source_provider", "destination_id", "destination_name", "state_region",
    "town_or_area", "commons_file_title", "file_page_url", "image_url",
    "license", "license_url", "photographer_or_author", "credit",
    "image_description", "candidate_status", "license_status", "approved_for_app",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def license_label(result: dict) -> str:
    code = str(result.get("license") or "").lower()
    version = str(result.get("license_version") or "").strip()
    labels = {
        "cc0": "CC0" + (f" {version}" if version else ""),
        "pdm": "Public Domain Mark",
        "by": "CC BY" + (f" {version}" if version else ""),
        "by-sa": "CC BY-SA" + (f" {version}" if version else ""),
    }
    return labels.get(code, code.upper())


def search_one(destination: dict, page_size: int, retries: int, timeout: int) -> tuple[str, list[dict], str]:
    destination_name = (destination.get("destination_name") or "").strip()
    area = (destination.get("town_or_area") or "").strip()
    region = (destination.get("state_region") or "").strip()
    # Try the destination's distinctive name first, then progressively broader
    # locality searches. Do not append every locality to the landmark name:
    # generated catalogue variants otherwise suppress valid landmark matches.
    landmark_name = destination_name
    if area and landmark_name.casefold().startswith(area.casefold()):
        landmark_name = landmark_name[len(area):].strip(" -,:")
    queries = []
    for query in (destination_name, landmark_name, f"{area} Myanmar", f"{region} Myanmar"):
        query = " ".join(query.split())[:200]
        if query and query.casefold() not in {q.casefold() for q in queries}:
            queries.append(query)

    collected_results = []
    errors_seen = []
    for query in queries:
        params = urlencode({
            "q": query,
            "page_size": page_size,
            "license_type": "commercial,modification",
            "filter_dead": "true",
            "mature": "false",
        })
        request = Request(
            f"{API_URL}?{params}",
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        for attempt in range(retries + 1):
            try:
                with urlopen(request, timeout=timeout) as response:
                    candidate_payload = json.loads(response.read().decode("utf-8"))
                for item in candidate_payload.get("results", []):
                    item = dict(item)
                    item["_matched_query"] = query
                    collected_results.append(item)
                break
            except HTTPError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt >= retries:
                    errors_seen.append(f"HTTP {exc.code}: {exc.reason}")
                    break
                retry_after = exc.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after else 0
                except (TypeError, ValueError):
                    wait = 0
                time.sleep(min(wait, 30) if wait > 0 else min(3 * (2 ** attempt), 15))
            except (URLError, TimeoutError, json.JSONDecodeError) as exc:
                if attempt >= retries:
                    errors_seen.append(str(exc))
                    break
                time.sleep(min(2 * (2 ** attempt), 20))

    if not collected_results and errors_seen:
        return destination.get("destination_id", ""), [], "; ".join(errors_seen[:2])

    deduplicated = {}
    for item in collected_results:
        key = item.get("id") or item.get("url") or item.get("thumbnail")
        if key and key not in deduplicated:
            deduplicated[key] = item
    output = []
    for item in deduplicated.values():
        selected_query = item.get("_matched_query", "")
        license_code = str(item.get("license") or "").lower()
        # The API filter excludes NC/ND licenses; retain a defensive allow-list.
        license_ok = license_code in {"cc0", "pdm", "by", "by-sa"}
        title = str(item.get("title") or "").strip()
        tags = item.get("tags") or []
        tag_text = " ".join(
            str(tag.get("name", "")) for tag in tags if isinstance(tag, dict)
        )
        output.append({
            "source_provider": f"Openverse / {item.get('provider') or item.get('source') or 'unknown'}",
            "destination_id": destination.get("destination_id", ""),
            "destination_name": destination.get("destination_name", ""),
            "state_region": destination.get("state_region", ""),
            "town_or_area": destination.get("town_or_area", ""),
            "commons_file_title": title,
            "file_page_url": item.get("foreign_landing_url") or item.get("detail_url") or "",
            "image_url": item.get("url") or item.get("thumbnail") or "",
            "license": license_label(item),
            "license_url": item.get("license_url") or "",
            "photographer_or_author": item.get("creator") or "",
            "credit": item.get("attribution") or item.get("creator") or "",
            "image_description": " ".join(part for part in (title, tag_text, f"Search query: {selected_query}") if part),
            "candidate_status": "needs_manual_relevance_review",
            "license_status": "candidate_license_check_passed" if license_ok and item.get("license_url") else "license_needs_manual_review",
            "approved_for_app": "0",
        })
    return destination.get("destination_id", ""), output, ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-index", type=int, default=131, help="1-based first destination row (default: 131)")
    parser.add_argument("--limit", type=int, default=870, help="Number of destination rows; 0 means all remaining")
    parser.add_argument("--page-size", type=int, default=8, help="Maximum Openverse results per successful fallback query (1-20)")
    parser.add_argument("--workers", type=int, default=2, help="Concurrent API requests (default: 2)")
    parser.add_argument("--retries", type=int, default=2, help="Retries per destination (default: 2)")
    parser.add_argument("--timeout", type=int, default=25, help="HTTP timeout in seconds (default: 25)")
    parser.add_argument("--checkpoint-every", type=int, default=10, help="Save successful results every N completed destinations")
    parser.add_argument("--include-existing-images", action="store_true", help="Also search destinations that already have a manifest image")
    parser.add_argument(
        "--include-regional-catalog",
        action="store_true",
        help="Also search expanded_regional_catalog rows; many are generated locality variants and may not represent independently verified attractions",
    )
    args = parser.parse_args()

    if args.start_index < 1 or args.limit < 0:
        parser.error("--start-index must be >= 1 and --limit must be >= 0")
    if not 1 <= args.page_size <= 20 or args.workers < 1 or args.retries < 0 or args.timeout < 1 or args.checkpoint_every < 1:
        parser.error("--page-size must be 1-20, --workers >= 1, --retries >= 0, --timeout >= 1 and --checkpoint-every >= 1")

    destinations = read_csv(DESTINATIONS)
    start = args.start_index - 1
    batch = destinations[start:] if args.limit == 0 else destinations[start:start + args.limit]
    if not batch:
        raise ValueError("Requested destination range is empty.")

    regional_skipped = 0
    if not args.include_regional_catalog:
        before = len(batch)
        batch = [row for row in batch if row.get("source_group", "") != "expanded_regional_catalog"]
        regional_skipped = before - len(batch)

    existing_manifest = {row.get("destination_id", ""): row for row in read_csv(MANIFEST)}
    if not args.include_existing_images:
        batch = [
            row for row in batch
            if not (existing_manifest.get(row.get("destination_id", ""), {}).get("image_path") or "").strip()
        ]

    print(f"Expanded regional catalogue rows skipped (likely generated locality variants): {regional_skipped}", flush=True)
    print(f"Destinations queued for Openverse: {len(batch)}", flush=True)
    if not batch:
        print("No eligible destinations in this row range after source-group and existing-image filters.")
        return
    previous = read_csv(OUTPUT) if OUTPUT.exists() else []
    current_rows = previous
    errors: list[tuple[str, str]] = []
    completed = 0
    pending_rows: list[dict] = []
    successful_ids: set[str] = set()

    def save_checkpoint() -> None:
        nonlocal current_rows, pending_rows, successful_ids
        refreshed_ids = successful_ids
        merged = [
            row for row in current_rows
            if not (
                row.get("destination_id", "") in refreshed_ids
                and str(row.get("source_provider", "")).startswith("Openverse")
            )
        ]
        merged.extend(pending_rows)
        fieldnames = list(dict.fromkeys(FIELDS + [key for row in merged for key in row.keys()]))
        seen = set()
        unique = []
        for row in merged:
            key = (
                row.get("destination_id", ""),
                row.get("source_provider", ""),
                row.get("commons_file_title", ""),
                row.get("image_url", ""),
            )
            if key not in seen:
                seen.add(key)
                unique.append(row)

        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        temp_output = OUTPUT.with_suffix(OUTPUT.suffix + ".tmp")
        with temp_output.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(unique)
        temp_output.replace(OUTPUT)
        current_rows = unique
        pending_rows = []
        successful_ids = set()
        print(
            f"  CHECKPOINT SAVED: {len(current_rows)} total candidates in "
            f"{OUTPUT.relative_to(ROOT)}",
            flush=True,
        )

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(search_one, row, args.page_size, args.retries, args.timeout): row
            for row in batch
        }
        for future in as_completed(futures):
            destination = futures[future]
            did = destination.get("destination_id", "")
            try:
                did, found, error = future.result()
            except Exception as exc:
                found, error = [], f"Unexpected worker error: {type(exc).__name__}: {exc}"

            completed += 1
            if error:
                errors.append((did, error))
                print(f"[{completed}/{len(batch)}] {did} {destination.get('destination_name')}: ERROR {error}", flush=True)
            else:
                pending_rows.extend(found)
                successful_ids.add(did)
                print(f"[{completed}/{len(batch)}] {did} {destination.get('destination_name')}: {len(found)} result(s)", flush=True)

            if completed % args.checkpoint_every == 0 or completed == len(batch):
                if successful_ids:
                    save_checkpoint()

    print("\nOPENVERSE CANDIDATE COLLECTION COMPLETE")
    print(f"Destinations searched: {len(batch)}")
    print(f"Openverse candidates currently stored: {sum(1 for row in current_rows if str(row.get('source_provider', '')).startswith('Openverse'))}")
    print(f"Total combined candidates: {len(current_rows)}")
    print(f"API errors: {len(errors)}")
    print(f"Output: {OUTPUT.relative_to(ROOT)}")
    print("Successful searches are checkpointed during collection; failed destinations retain their previous candidate rows.")
    print("Openverse aggregates multiple openly licensed image providers. Results still require destination relevance and source-license verification.")
    if errors:
        print("Failed destination IDs: " + ", ".join(did for did, _ in errors))


if __name__ == "__main__":
    main()
