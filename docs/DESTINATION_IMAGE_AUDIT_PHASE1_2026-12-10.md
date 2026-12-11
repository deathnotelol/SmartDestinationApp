# Destination Image Audit — Phase 1 (2026-12-10)

Read-only audit of destination images. **No files were downloaded or modified.**

Data sources inspected:
- `data/myanmar_1000_tourist_destinations_enriched.csv` (destination catalogue)
- `data/supporting/destination_images.csv` (image manifest, 13 columns)
- `reports/destination_image_coverage.json`, `reports/destination_image_missing.csv`
- `src/database.py`, `src/image_storage.py`, `docs/DESTINATION_IMAGE_VISUAL_AUDIT_2026-12-10.md`

## 1. Totals

| Metric | Value |
|---|---|
| Total destinations in catalogue | 1,007 |
| Manifest rows | 1,007 (1:1 mapping by `destination_id`) |
| Catalogue IDs with no manifest row | 0 |
| Manifest IDs not in catalogue | 0 |
| Destinations with a displayable image | 241 (23.9%) |
| Destinations with no image | 766 (76.1%) |

## 2. Image storage structure and mapping method

- **Manifest (source of truth):** `data/supporting/destination_images.csv`, keyed by `destination_id`. Columns:
  `destination_id, destination_name, state_region, town_or_area, image_path, source_url, photographer, license, attribution, is_primary, image_status, verification_status, notes`.
- **`image_path`** holds one or more comma-separated URLs. Two kinds are used:
  - Remote display URLs, e.g. `https://thumb.wikimedia.org/wikipedia/commons/thumb/...` (not copied into the repo).
  - Repository URLs, e.g. `https://raw.githubusercontent.com/deathnotelol/SmartDestinationApp/main/data/images/<ID>/<file>`.
- **Local binaries:** `data/images/<destination_id>/<slug>_<10-hex-hash>.<ext>` (`.jpg/.jpeg/.png/.webp`). A few legacy files also sit loose in `data/images/`.
- **Runtime mapping:** `src/database.py` reads the catalogue, then overlays the manifest `image_path` when the DB has no usable image ([database.py](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/src/database.py#L445-L513)). No SQLite re-import is needed for manifest changes.
- **Admin uploads:** `src/image_storage.py` commits new photos to `data/images/<ID>/` on GitHub and updates the manifest ([image_storage.py](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/src/image_storage.py#L96-L149)). Filename pattern: `slugified_name_<10-hex>.<ext>`.

## 3. Destinations WITH an existing image (241)

By `image_status`:

| image_status | Count |
|---|---|
| `manual_upload` | 41 |
| `candidate_selected` | 177 |
| `commons_geotagged_photo` | 19 |
| `commons_remote_verified` | 4 |

By `verification_status` (how trustworthy the match is):

| verification_status | Count | Meaning |
|---|---|---|
| `visual_match_checked_2026-12-10` | 4 | Visually verified |
| `visual_or_file_description_and_license_checked_2026-12-10` | 3 | Visually/file-description verified |
| `visual_and_license_checked_2026-12-10` | 1 | Visually + license verified |
| `geotagged_photo_needs_visual_review` | 19 | Real geotagged photo, identity unreviewed |
| `manually_uploaded_by_project_team` | 37 | Team upload, provenance not recorded |
| `automated_text_match_not_visual_verified` | 118 | Auto text match, not visually verified |
| `automated_text_triage_only_not_visual_verified` | 59 | Auto text triage, not visually verified |
| `no_geotagged_commons_photo_found` | 766 | No image (see section 4) |

**Only 8 images are visually verified.** 196 of the 241 are automated text matches or unverified manual uploads.

## 4. Destinations with MISSING images (766)

All 766 are `image_status = missing_real_photo`, `image_path` empty. Breakdown:

By region (top): Shan 83, Sagaing 70, Mandalay 64, Yangon 58, Bago 57, Magway 57, Mon 56, Ayeyarwady 54, Tanintharyi 50, Kachin 46, Rakhine 46, Chin 40, Kayah 30, Kayin 30, Naypyidaw 25.
By category: Nature 211, Culture 189, Religious 177, Shopping 146, History 27, Beach 7, Food and drink 5, Adventure 3, Entertainment 1.

Full list: [destination_image_missing.csv](file:///c:/Users/sawna/OneDrive/Desktop/SmartDestinationApp/reports/destination_image_missing.csv).

## 5. Broken image references

- **Broken repository references: 0.** All 77 `raw.githubusercontent.com/.../data/images/...` URLs resolve to files that exist on disk.
- **Manifest rows missing attribution:** 22 rows have an image but lack `source_url` / `photographer` / `license` (all `manual_upload`). See section 7.
- **Orphan files:** 18 local image files are present in `data/images/` but not referenced by any manifest row (e.g. `MM002/sule_pagoda_67c4c75f08.jpg`, 2 extra `MM001/*`, extra `MM020`, `MM045`, `MM100` files, and loose root-level files such as `bagan_1_c259c6.jpg`, `place_1_4021c9.jpg`). These are dead assets, not broken links.

## 6. Existing images that may NOT match the actual place

| ID | Destination | Problem | Evidence |
|---|---|---|---|
| MM057 | Mrauk-U Archaeological Area (Rakhine) | **Foreign image — clearly wrong place** | Image source is `File:In archaeological area of Syracuse, 12M1978.jpg` (Syracuse, **Italy**), `image_status=candidate_selected`, never visually verified |
| MM103 | The Secretariat (Yangon) | **Foreign image — clearly wrong place** | Source `File:The Secretariat Building in New Delhi, India.jpg` (New Delhi, **India**) by Matthew T Rader; destination is Yangon |
| MM002 | Sule Pagoda (Yangon) | Quarantined local binary; manifest now shows an unverified candidate | `docs/DESTINATION_IMAGE_VISUAL_AUDIT_2026-12-10.md` flags the stored pixels; manifest row remains `candidate_selected` / `automated_text_match_not_visual_verified` |

Additionally, 177 `candidate_selected` rows are explicitly labelled "not visually verified", so their identity is not guaranteed. The 19 `commons_geotagged_photo` rows are real geotagged photos but still need visual confirmation.

## 7. Rows with an image but incomplete attribution (22)

All `manual_upload`, `source_url`/`photographer`/`license` all empty:
MM007, MM010, MM021, MM046, MM052, MM055, MM056, MM075, MM194, MM195, MM196, MM197, MM199, MM200, MM201, MM202, MM203, MM204, MM205, MM206, MM242, MM367.

These display an image but carry no licence/credit information.

## 8. Summary for Phase 2 planning

- Missing images to potentially fill: **766**.
- Existing images to preserve untouched: **241**.
- **Do not fill** until their wrong/foreign image is replaced or quarantined: **MM057, MM103** (and re-check MM002).
- Priority for accuracy over coverage: many missing destinations are generic (Nature/Culture/Shopping) where a specific, verifiable photo may not exist; those should be left empty rather than filled with a look-alike.

## 9. Constraints carried into Phase 2

1. Do not modify application source, schema, APIs, models, or config.
2. Do not replace/overwrite/duplicate any existing valid image.
3. Add real photographs only for confirmed-missing destinations.
4. Prefer Wikimedia Commons / reputable public sources; no AI art, no unrelated stock.
5. Record destination ID, original image URL, source page, author, license, local filename.
6. If identity or license is uncertain, leave the destination empty rather than guess.
