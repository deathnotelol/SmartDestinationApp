#!/usr/bin/env python3
"""Download openly licensed destination-photo candidates from Wikimedia Commons.

Run on the user's own computer (not GitHub Actions/Codespaces). The script:
- reads the project catalogue and image manifest;
- searches Commons using each missing destination's name and locality;
- accepts only CC0, public-domain, CC BY, and CC BY-SA licenses;
- downloads one high-text-match candidate per destination;
- records source, creator, license and a clear pending visual-review status;
- optionally commits and pushes the images + manifest to GitHub.

Important: Commons metadata and text matching do not prove that a photo depicts
the exact landmark. Review the downloaded files before treating them as verified.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data/myanmar_1000_tourist_destinations_enriched.csv"
MANIFEST = ROOT / "data/supporting/destination_images.csv"
IMAGE_ROOT = ROOT / "data/images"
REPORT = ROOT / "reports/commons_local_download_report.json"
API = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "SmartDestinationAppPhotoResearch/1.0 (educational project; contact via GitHub repository)"
ALLOWED_LICENSES = (
    "CC0", "CC BY", "CC BY-SA", "Public domain", "Public Domain",
)
FIELDS = [
    "destination_id", "destination_name", "state_region", "town_or_area",
    "image_path", "source_url", "photographer", "license", "attribution",
    "is_primary", "image_status", "verification_status", "notes",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"Required file not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def plain(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", html.unescape(value or ""))
    return re.sub(r"\s+", " ", value).strip()


def get_json(params: dict[str, str]) -> dict:
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=35) as response:
        return json.loads(response.read().decode("utf-8"))


def tokens(value: str) -> set[str]:
    return {x for x in re.findall(r"[a-z0-9]+", value.lower()) if len(x) > 2}


def license_allowed(name: str) -> bool:
    n = re.sub(r"\\s+", " ", (name or "").strip().lower())
    # Exclude non-commercial and other restricted variants; allow only the
    # standard CC0 / CC BY / CC BY-SA families and public-domain labels.
    if "noncommercial" in n or "non-commercial" in n or "nc" in re.split(r"[- ]", n):
        return False
    return (
        n.startswith("cc0")
        or n.startswith("cc by ")
        or n.startswith("cc by-sa ")
        or n.startswith("public domain")
    )


def choose_candidate(destination: dict[str, str]) -> dict | None:
    name = destination.get("destination_name", "").strip()
    locality = destination.get("town_or_area", "").strip()
    region = destination.get("state_region", "").strip()
    query = " ".join(x for x in (name, locality, region, "Myanmar") if x)
    data = get_json({
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrsearch": query,
        "gsrnamespace": "6",
        "gsrlimit": "25",
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": "1600",
    })
    pages = list(data.get("query", {}).get("pages", {}).values())
    wanted = tokens(name)
    locality_tokens = tokens(locality)
    candidates = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        title = page.get("title", "")
        title_text = title.replace("File:", "").replace("_", " ")
        desc = plain(meta.get("ImageDescription", {}).get("value", ""))
        haystack = tokens(title_text + " " + desc)
        overlap = len(wanted & haystack) / max(1, len(wanted))
        locality_match = bool(locality_tokens & haystack)
        exact_phrase = name.lower() in title_text.lower()
        score = overlap + (0.35 if locality_match else 0) + (0.6 if exact_phrase else 0)
        license_name = plain(meta.get("LicenseShortName", {}).get("value", ""))
        url = info.get("url", "")
        source = "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
        if not url or not license_allowed(license_name):
            continue
        if overlap < 0.55 and not exact_phrase:
            continue
        candidates.append({
            "score": score, "title": title, "url": url, "source": source,
            "license": license_name,
            "author": plain(meta.get("Artist", {}).get("value", "")),
            "credit": plain(meta.get("Credit", {}).get("value", "")),
            "description": desc[:500],
        })
    if not candidates:
        return None
    return sorted(candidates, key=lambda x: x["score"], reverse=True)[0]


def download(url: str, destination: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as response:
        data = response.read()
    if len(data) < 8_000:
        raise ValueError("Downloaded file is unexpectedly small")
    if not (data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG") or data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        raise ValueError("Downloaded response is not a recognized JPEG/PNG/WebP image")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)


def git_push() -> None:
    commands = [
        ["git", "add", "data/images", "data/supporting/destination_images.csv", "reports/commons_local_download_report.json"],
        ["git", "diff", "--cached", "--quiet"],
    ]
    subprocess.run(commands[0], cwd=ROOT, check=True)
    diff = subprocess.run(commands[1], cwd=ROOT)
    if diff.returncode == 0:
        print("No new files to commit.")
        return
    if diff.returncode != 1:
        raise SystemExit("Could not inspect staged Git changes.")
    subprocess.run(["git", "commit", "-m", "Add openly licensed destination photo candidates"], cwd=ROOT, check=True)
    subprocess.run(["git", "push", "origin", "HEAD:main"], cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=40, help="Maximum missing destinations to search (default: 40)")
    parser.add_argument("--region", action="append", default=[], help="Only include a state/region; may be repeated")
    parser.add_argument("--push", action="store_true", help="Commit and push downloaded files + manifest to origin/main")
    parser.add_argument("--delay", type=float, default=1.2, help="Seconds between Commons searches")
    args = parser.parse_args()

    destinations = read_csv(CATALOGUE)
    manifest = read_csv(MANIFEST)
    by_id = {r.get("destination_id", "").strip(): r for r in manifest}
    region_filter = {x.casefold() for x in args.region}
    targets = []
    for d in destinations:
        did = d.get("destination_id", "").strip()
        current = by_id.get(did, {})
        if current.get("image_path", "").strip():
            continue
        if region_filter and d.get("state_region", "").casefold() not in region_filter:
            continue
        targets.append(d)
    targets = targets[:max(0, args.limit)]

    print(f"Missing-image destinations selected: {len(targets)}")
    downloaded, skipped, errors = [], [], []
    for index, d in enumerate(targets, 1):
        did = d["destination_id"].strip()
        name = d["destination_name"].strip()
        try:
            candidate = choose_candidate(d)
            if not candidate:
                skipped.append({"destination_id": did, "destination_name": name, "reason": "No sufficiently close openly licensed Commons result"})
                print(f"[{index}/{len(targets)}] NO MATCH - {did} {name}")
            else:
                ext = Path(urllib.parse.urlparse(candidate["url"]).path).suffix.lower()
                if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
                    ext = ".jpg"
                slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:48] or did.lower()
                digest = hashlib.sha1(candidate["url"].encode()).hexdigest()[:8]
                local = IMAGE_ROOT / did / f"{slug}_{digest}{ext}"
                download(candidate["url"], local)
                raw_url = f"https://raw.githubusercontent.com/deathnotelol/SmartDestinationApp/main/data/images/{did}/{local.name}"
                author = candidate["author"] or candidate["credit"] or "Not stated on Commons file page"
                attribution = f"{author}; {candidate['license']}; source: {candidate['source']}"
                row = by_id.get(did) or {
                    "destination_id": did, "destination_name": name,
                    "state_region": d.get("state_region", ""),
                    "town_or_area": d.get("town_or_area", ""),
                }
                row.update({
                    "image_path": raw_url,
                    "source_url": candidate["source"],
                    "photographer": author,
                    "license": candidate["license"],
                    "attribution": attribution,
                    "is_primary": "1",
                    "image_status": "commons_search_candidate",
                    "verification_status": "needs_visual_review",
                    "notes": "Downloaded automatically from Wikimedia Commons using title/description matching. Exact landmark identity is NOT visually verified; inspect before production use. Candidate title: " + candidate["title"],
                })
                by_id[did] = row
                downloaded.append({"destination_id": did, "destination_name": name, "file": str(local.relative_to(ROOT)), "source": candidate["source"], "license": candidate["license"], "match_score": round(candidate["score"], 3)})
                print(f"[{index}/{len(targets)}] DOWNLOADED - {did} {name} ({candidate['license']})")
        except Exception as exc:
            errors.append({"destination_id": did, "destination_name": name, "error": str(exc)})
            print(f"[{index}/{len(targets)}] ERROR - {did} {name}: {exc}", file=sys.stderr)
        time.sleep(max(0, args.delay))

    # Keep manifest in catalogue order and retain any additional existing records.
    ordered = []
    for d in destinations:
        row = by_id.get(d.get("destination_id", "").strip())
        if row:
            ordered.append(row)
    known = {r.get("destination_id", "") for r in ordered}
    ordered.extend(r for r in manifest if r.get("destination_id", "") not in known)
    write_csv(MANIFEST, ordered)

    report = {
        "source": "Wikimedia Commons API",
        "selected_missing_destinations": len(targets),
        "downloaded": len(downloaded),
        "no_match": len(skipped),
        "errors": len(errors),
        "downloaded_items": downloaded,
        "skipped_items": skipped,
        "errors_detail": errors,
        "note": "All downloaded files remain candidates pending visual identity review. License metadata is copied from the Commons file page; confirm it before final publication.",
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\nSUMMARY")
    print(json.dumps({k: report[k] for k in ("selected_missing_destinations", "downloaded", "no_match", "errors")}, indent=2))
    if args.push:
        git_push()
        print("Pushed changes to origin/main.")


if __name__ == "__main__":
    main()
