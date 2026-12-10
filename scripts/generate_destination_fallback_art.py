#!/usr/bin/env python3
"""Create a generated illustrative SVG fallback for every destination without an image.

These are original, deterministic vector illustrations, not photographs and not
claims of exact landmark depiction. Existing sourced/manual photos are preserved.
"""
from __future__ import annotations

import csv
import hashlib
import html
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
MANIFEST = ROOT / "data" / "supporting" / "destination_images.csv"
OUTPUT_DIR = ROOT / "data" / "images" / "generated"
OWNER_REPO = "deathnotelol/SmartDestinationApp"
FIELDS = [
    "destination_id", "destination_name", "state_region", "town_or_area",
    "image_path", "source_url", "photographer", "license", "attribution",
    "is_primary", "image_status", "verification_status", "notes",
]

PALETTES = {
    "religious": ("#f7c873", "#d96b42", "#7f3d35", "#f4e5bd"),
    "pagoda": ("#f7c873", "#d96b42", "#7f3d35", "#f4e5bd"),
    "temple": ("#f7c873", "#d96b42", "#7f3d35", "#f4e5bd"),
    "mountain": ("#b7d7d8", "#548b83", "#315c5a", "#f5dfad"),
    "hill": ("#b7d7d8", "#548b83", "#315c5a", "#f5dfad"),
    "water": ("#a9dce5", "#4c9fb2", "#286477", "#f8dca5"),
    "lake": ("#a9dce5", "#4c9fb2", "#286477", "#f8dca5"),
    "river": ("#a9dce5", "#4c9fb2", "#286477", "#f8dca5"),
    "beach": ("#f6d89a", "#4ca6b5", "#287181", "#fff0c8"),
    "island": ("#f6d89a", "#4ca6b5", "#287181", "#fff0c8"),
    "forest": ("#b8d3a1", "#5f936c", "#315d4d", "#f2d69a"),
    "waterfall": ("#b8d9d1", "#579f9b", "#326c70", "#f4e3b9"),
    "cave": ("#d5c5ad", "#9b8268", "#594b43", "#f2d79f"),
    "urban": ("#c7d6e8", "#7c9fbd", "#465d78", "#f3d7a2"),
}
DEFAULT = ("#d7d8c4", "#779b87", "#426c61", "#f2d7a0")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def palette_for(row: dict[str, str]) -> tuple[str, str, str, str]:
    text = " ".join((row.get(k) or "") for k in
                    ("category", "attraction_type", "landscape_type", "destination_name")).casefold()
    for key, palette in PALETTES.items():
        if key in text:
            return palette
    return DEFAULT


def svg_for(row: dict[str, str]) -> str:
    name = html.escape((row.get("destination_name") or "Myanmar destination").strip())
    area = html.escape(" · ".join(x for x in (
        (row.get("town_or_area") or "").strip(),
        (row.get("state_region") or "").strip()
    ) if x))
    category = html.escape((row.get("attraction_type") or row.get("category") or "Travel destination").strip())
    seed = int(hashlib.sha256((row.get("destination_id") or name).encode()).hexdigest()[:8], 16)
    sky, mid, dark, sun = palette_for(row)
    shift = seed % 100
    hill_a = 410 + shift
    hill_b = 470 - shift // 2
    pagoda_x = 600 + (seed % 90) - 45
    pagoda = any(k in (category + " " + name).casefold() for k in ("pagoda", "temple", "religious", "monastery", "stupa"))
    water = any(k in (category + " " + name).casefold() for k in ("lake", "river", "water", "beach", "island"))
    landmark = (
        f'<g transform="translate({pagoda_x} 0)"><path d="M-105 570 L105 570 L80 535 L-80 535Z" fill="{dark}"/>'
        f'<path d="M-68 535 L-48 420 L0 350 L48 420 L68 535Z" fill="{sun}" stroke="{dark}" stroke-width="7"/>'
        f'<path d="M-48 420 Q0 390 48 420 M-35 455 Q0 430 35 455 M-25 490 Q0 470 25 490" fill="none" stroke="{dark}" stroke-width="7"/>'
        f'<path d="M-9 350 L0 300 L9 350Z" fill="{sun}" stroke="{dark}" stroke-width="5"/></g>'
        if pagoda else
        f'<path d="M0 565 Q180 {hill_a} 350 490 Q560 {hill_b} 760 505 Q980 420 1200 500 L1200 800 L0 800Z" fill="{mid}"/>'
    )
    if water:
        foreground = f'<path d="M0 590 Q250 555 500 595 T1200 585 L1200 800 L0 800Z" fill="{dark}" opacity=".88"/><path d="M90 650 Q250 630 410 650 T730 650 T1100 650" fill="none" stroke="{sun}" stroke-width="8" opacity=".8"/>'
    else:
        foreground = f'<path d="M0 650 Q260 600 520 660 T1200 635 L1200 800 L0 800Z" fill="{dark}" opacity=".85"/>'
    stars = "".join(
        f'<circle cx="{80 + ((seed >> (i % 16)) + i * 137) % 1040}" cy="{75 + (i * 47 + shift) % 210}" r="{3 + i % 4}" fill="#fff8dc" opacity=".75"/>'
        for i in range(12)
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800" role="img" aria-labelledby="title desc">
<title id="title">{name} — illustrative destination artwork</title>
<desc id="desc">Generated vector illustration representing a Myanmar travel destination. This is not a verified photograph of the exact site.</desc>
<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="{sky}"/><stop offset="1" stop-color="#f6e8c9"/></linearGradient><linearGradient id="glow" x2="0" y2="1"><stop stop-color="{sun}"/><stop offset="1" stop-color="#e7a35e"/></linearGradient></defs>
<rect width="1200" height="800" fill="url(#sky)"/><circle cx="940" cy="175" r="82" fill="url(#glow)" opacity=".95"/>{stars}
<path d="M0 500 Q190 330 370 485 Q590 290 790 480 Q990 310 1200 455 L1200 800 L0 800Z" fill="{mid}" opacity=".55"/>
{landmark}{foreground}
<rect x="54" y="54" width="1092" height="692" rx="34" fill="none" stroke="#fff8e8" stroke-width="5" opacity=".8"/>
<rect x="72" y="604" width="1056" height="132" rx="22" fill="#172d35" opacity=".83"/>
<text x="108" y="660" fill="#fff8e8" font-family="Arial, sans-serif" font-size="39" font-weight="700">{name[:58]}</text>
<text x="110" y="704" fill="#f5dba9" font-family="Arial, sans-serif" font-size="23">{area[:90]}</text>
<text x="1090" y="105" text-anchor="end" fill="#fff" font-family="Arial, sans-serif" font-size="18" letter-spacing="4">MYANMAR · TRAVEL</text>
</svg>'''


def main() -> None:
    destinations = read_csv(CATALOGUE)
    current = read_csv(MANIFEST) if MANIFEST.exists() else []
    by_id = {r.get("destination_id", "").strip(): dict(r) for r in current}
    generated = 0
    preserved = 0
    for d in destinations:
        did = (d.get("destination_id") or "").strip()
        if not did:
            continue
        row = by_id.get(did, {})
        for key in ("destination_id", "destination_name", "state_region", "town_or_area"):
            row[key] = (d.get(key) or "").strip()
        existing = (row.get("image_path") or "").strip()
        if existing:
            preserved += 1
            by_id[did] = row
            continue
        filename = f"{did}.svg"
        path = OUTPUT_DIR / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(svg_for(d), encoding="utf-8")
        repo_path = f"data/images/generated/{filename}"
        raw_url = f"https://raw.githubusercontent.com/{OWNER_REPO}/main/{repo_path}"
        row.update({
            "image_path": raw_url,
            "source_url": f"https://github.com/{OWNER_REPO}/blob/main/{repo_path}",
            "photographer": "SmartDestinationApp project (programmatically generated SVG)",
            "license": "Original project-generated artwork; no external image asset",
            "attribution": "Generated illustration by the SmartDestinationApp project",
            "is_primary": "1",
            "image_status": "generated_illustration",
            "verification_status": "generated_not_photographic",
            "notes": "Original deterministic vector artwork generated for catalogue coverage. Illustrative category/locality representation only; NOT a photograph and NOT a verified depiction of the exact attraction. No external image source used.",
        })
        by_id[did] = row
        generated += 1
    rows = [by_id[(d.get("destination_id") or "").strip()] for d in destinations
            if (d.get("destination_id") or "").strip() in by_id]
    write_csv(MANIFEST, rows)
    print(f"Catalogue destinations: {len(destinations)}")
    print(f"Manifest rows: {len(rows)}")
    print(f"Existing images preserved: {preserved}")
    print(f"Generated illustrative SVGs: {generated}")
    print(f"Destinations with image path: {sum(bool((r.get('image_path') or '').strip()) for r in rows)}")
    print(f"Generated artwork directory: {OUTPUT_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
