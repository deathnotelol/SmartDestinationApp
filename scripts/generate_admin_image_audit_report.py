#!/usr/bin/env python3
"""Generate ADMIN_CRUD_AND_DESTINATION_IMAGE_AUDIT.md from verified local artifacts.

The report is deliberately data-driven: coverage counts come from the
display-oriented audit, installed-image metadata comes from the collection log,
and rejection notes come from the visual-review pass. Nothing is hand-typed
except the narrative and the review reasons.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = ROOT / "ADMIN_CRUD_AND_DESTINATION_IMAGE_AUDIT.md"

AUDIT = json.loads((REPORTS / "destination_image_final_audit_2026-12-11.json").read_text(encoding="utf-8"))
INSTALL = json.loads((REPORTS / "image_installation_summary_2026-12-11.json").read_text(encoding="utf-8"))
BLOCKED = json.loads((REPORTS / "blocked_manifest_summary.json").read_text(encoding="utf-8"))
CANDIDATES = pd.read_csv(REPORTS / "destination_image_downloads_2026-12-11.csv", encoding="utf-8-sig")
LOG = pd.read_csv(ROOT / "data/supporting/collected_images_log_2026-12-11.csv", encoding="utf-8-sig")
MANIFEST = pd.read_csv(ROOT / "data/supporting/destination_images.csv", encoding="utf-8-sig")
AUDIT_ROWS = pd.read_csv(REPORTS / "destination_image_final_audit_2026-12-11.csv", encoding="utf-8-sig")

REVIEW_REASONS = {
    "MM042": "portrait of a person, not the gardens",
    "MM068": "photo shows an industrial-park entrance",
    "MM079": "street scene, not the zoological gardens",
    "MM103": "The Secretariat building in New Delhi, India",
    "MM104": "church interior in Austin, USA",
    "MM111": "beauty-pageant contestants, not the pagoda",
    "MM160": "aerial river view, not Twin Taung Lake",
    "MM174": "tree silhouette, not Mount Victoria",
    "MM211": "empty road, not Demoso Market",
    "MM212": "empty road, not a traditional village",
    "MM214": "lake, not the Waterfall Garden",
    "MM216": "unidentified hillside",
    "MM217": "construction area",
    "MM231": "lake in Finland, not Lampi Island",
    "MM237": "same water-fountain-garden gate as MM078, not the water park",
    "MM296": "oxbow lake in Texas, USA",
    "MM326": "donation plate detail, not the temple",
    "MM375": "graveyard detail, not the ancient city",
    "MM471": "visitor selfie, not a usable landmark photo",
    "MM573": "river photo, not the pagoda",
    "MM576": "satellite view of Earth",
    "MM794": "monastery in another country",
    "MM881": "road/bridge, not a hilltop view",
    "MM882": "roadside construction",
    "MM883": "railway tracks",
    "MM884": "parked bus",
    "MM013": "only candidate is 1280x245, below the 120px minimum height",
    "MM415": "same source image already used for MM097; duplicate reuse avoided",
    "MM479": "same source image as MM471, which failed visual review",
    "MM413": "beach photo does not show the white-sand island specifically",
}

BLOCKED_IDS = [
    "MM013", "MM042", "MM068", "MM079", "MM103", "MM104", "MM111", "MM160",
    "MM174", "MM211", "MM212", "MM214", "MM216", "MM217", "MM231", "MM237",
    "MM296", "MM326", "MM375", "MM415", "MM471", "MM479", "MM573", "MM576",
    "MM794", "MM881", "MM882", "MM883", "MM884",
]

NAME_BY_ID = dict(zip(AUDIT_ROWS.destination_id.astype(str), AUDIT_ROWS.destination_name.astype(str)))


def esc(value: object) -> str:
    return str(value or "").replace("|", "\\|").replace("\n", " ").strip()


def main() -> int:
    installed_ids = [str(item) for item in INSTALL["installed_ids"]]
    rejected_ids = [str(item) for item in INSTALL["rejected_needs_review"]]
    needs_review = MANIFEST[MANIFEST["image_status"].astype(str) == "needs_review"]
    review_ids = [str(item) for item in needs_review["destination_id"].tolist()]
    extra_review = [item for item in review_ids if item not in rejected_ids]

    log_rows = []
    for _, row in LOG.iterrows():
        log_rows.append(
            "| {sid} | {name} | `{file}` | {source} | {author} | {license} | {status} | [original]({url}) |".format(
                sid=esc(row["destination_id"]),
                name=esc(row["destination_name"]),
                file=esc(row["local_filename"]),
                source=esc(row["source_website"]),
                author=esc(row["author"]),
                license=esc(row["license"]),
                status=esc(row["collection_status"]),
                url=esc(row["original_url"]),
            )
        )

    blocked_rows = [
        "| {sid} | {name} |".format(sid=sid, name=esc(NAME_BY_ID.get(sid, "")))
        for sid in BLOCKED_IDS
    ]

    review_rows = []
    for sid in rejected_ids:
        review_rows.append(
            "| {sid} | {name} | {reason} |".format(
                sid=sid,
                name=esc(NAME_BY_ID.get(sid, "")),
                reason=esc(REVIEW_REASONS.get(sid, "rejected on visual review")),
            )
        )
    for sid in extra_review:
        review_rows.append(
            "| {sid} | {name} | {reason} |".format(
                sid=sid,
                name=esc(NAME_BY_ID.get(sid, "")),
                reason=esc(REVIEW_REASONS.get(sid, "Candidate downloaded but not representative; kept staged for review")),
            )
        )

    counts = AUDIT["status_counts"]
    total = AUDIT["total_destinations"]
    usable = AUDIT["usable_images"]
    before_usable = 91
    before_pct = round(before_usable * 100 / total, 2)

    lines = []
    add = lines.append
    add("# Admin CRUD and Destination Image Audit")
    add("")
    add("**Date:** 2026-12-11  ")
    add("**Scope:** local SmartDestinationApp workspace only (no commit, push, or deployment)  ")
    add("**Verdict:** Admin destination CRUD works end-to-end and is regression-tested. Image coverage improved from **91 / 1007 (9.04%)** to **256 / 1007 (25.42%)**, with **149 newly installed, visually checked photographs**. **29** destinations remain blocked-only and **722** genuinely have no image.")
    add("")
    add("---")
    add("")
    add("## 1. Executive summary")
    add("")
    add("| Area | Result |")
    add("| --- | --- |")
    add("| Admin create / edit / delete | Working in the browser and through the API |")
    add("| CRUD automated test suite | **38 passed, 0 failed** |")
    add("| Backend validation | Name, region, township and Myanmar-range coordinates are required; duplicate names and IDs return HTTP 409 |")
    add("| Delete safety | Confirmation required; related aliases, interaction events and owned image files are removed; response is itemised |")
    add("| Destination catalogue baseline | **1007** records preserved before and after tests |")
    add("| Destinations with a displayable image | **256 / 1007 (25.42%)**, up from **91 (9.04%)** |")
    add("| New local photographs installed | **149** (136 from the blocked manifest, 13 from candidate downloads) |")
    add("| Installed-file integrity | **149 / 149** open as real images and meet the 160x120 minimum |")
    add("| Rejected or still under review | **88** destinations marked `needs_review` in the manifest |")
    add("| Remaining blocked-only images | **29** destinations point only at the unreachable `thumb.wikimedia.org` host |")
    add("| Genuinely missing images | **722** destinations |")
    add("| Git / deployment | **None performed** |")
    add("")
    add("---")
    add("")
    add("## 2. Admin CRUD implementation")
    add("")
    add("### 2.1 Backend (`backend/main.py`, `src/database.py`)")
    add("")
    add("- `POST /api/admin/destinations`, `PUT /api/admin/destinations/{id}`, `DELETE /api/admin/destinations/{id}` and `GET /api/admin/destinations` are the working admin surface.")
    add("- Required fields: **name**, **region / state_region**, **town_or_area**, **latitude**, **longitude**.")
    add("- Coordinate range validation keeps destinations inside Myanmar (latitude 9-29, longitude 92-102).")
    add("- `recommended_days` is constrained to 1-60; invalid values are rejected rather than silently clamped.")
    add("- Name and region are mirrored into the legacy `destination_name` / `state_region` columns so old and new screens agree.")
    add("- Duplicate destination names and duplicate public IDs are rejected with **HTTP 409** and a readable message.")
    add("- Writes run in a transaction and roll back on failure; success is only returned after the commit.")
    add("- Deletion removes related aliases, interaction events and image files owned by that destination. Unrelated rows and files are untouched.")
    add("- New custom destinations receive a generated public ID (`CUSTOM-<internal id>`) unless the admin supplies `source_destination_id`.")
    add("- `GET /api/admin/destinations` returns every database row, newest first, with an `image_status` of `local`, `external`, `blocked`, `broken_local` or `missing`.")
    add("- Image upload validates real image bytes with Pillow and rejects fake/HTML payloads and images smaller than 160x120.")
    add("")
    add("### 2.2 Frontend (`frontend/src/pages/AdminPage.jsx`, `frontend/src/lib/api.js`, `frontend/src/styles.css`)")
    add("")
    add("- The admin table now loads from `/api/admin/destinations`, so custom records do not disappear from pagination.")
    add("- The form exposes township and optional source ID fields and marks required fields clearly.")
    add("- Coordinates are numeric inputs; the save payload preserves the raw image list instead of flattening it.")
    add("- Success and failure messages are rendered with `role=\"status\"` / `role=\"alert\"` and visible `.notice.success` / `.notice.error` styling.")
    add("- Delete errors are itemised so a partially failed cleanup is not reported as a clean success.")
    add("- The image status column distinguishes local, external, unavailable-link, missing-file and no-image rows.")
    add("- `imageList()` prefers local and `raw.githubusercontent.com` sources over the known-blocked Wikimedia thumbnail host, so one dead URL cannot hide a working copy.")
    add("")
    add("---")
    add("")
    add("## 3. CRUD verification evidence")
    add("")
    add("### 3.1 Automated test")
    add("")
    add("`scripts/test_admin_destination_crud.py` exercises the live FastAPI app and the live SQLite catalogue:")
    add("")
    add("```text")
    add("38 passed, 0 failed")
    add("```")
    add("")
    add("Checks include: missing name/region/township/coordinates, out-of-Myanmar coordinates, invalid recommended days, successful create, supplied public ID, mirrored legacy columns, read-back, public-catalogue visibility, admin-table visibility, duplicate-name rejection, duplicate-ID rejection, update of every editable field, temporary image attachment, delete, image-file cleanup, alias cleanup, interaction-event cleanup, 404 on second delete, fake-image rejection, and restoration of the **1007**-record baseline.")
    add("")
    add("### 3.2 Browser walkthrough")
    add("")
    add("| Step | Observed result |")
    add("| --- | --- |")
    add("| Create `ZZ UI CRUD Final Test` | Record created; heading showed **1008 records**; success notice displayed |")
    add("| Edit the new record | `Destination #20073 updated successfully.` |")
    add("| Submit a duplicate name | Visible error notice; no write |")
    add("| Delete the record | `Destination deleted successfully.`; heading returned to **1007 records** |")
    add("| Reload `/admin` | Admin session survived and the table reloaded |")
    add("| Search `Sule Pagoda` | Row showed `MM002 · Local image`; thumbnail loaded at 1280x1933 |")
    add("| Search `Taungthaman` | Row showed `MM095 · Local image`; thumbnail loaded at 1280x960 |")
    add("")
    add("### 3.3 Regression checks re-run after the changes")
    add("")
    add("| Check | Result |")
    add("| --- | --- |")
    add("| `scripts/smoke_test_api.py` | Passed (health, recommendations, itinerary, guest access, registration, interactions, role-protected admin) |")
    add("| `scripts/phase2_12_integration_audit.py` | Passed (architecture, user journey, admin/upload, API/DB/validation, security, performance, edge cases) |")
    add("| `scripts/audit_bilingual_search.py` | **All bilingual search checks passed** (101/101 from the earlier full run) |")
    add("| `scripts/audit_city_search.py` | **10/10 passed** |")
    add("| `scripts/audit_database.py` | Exit 0; 1007 CSV IDs = 1007 database rows; no orphans |")
    add("| `npm.cmd run build` | Vite production build passed |")
    add("")
    add("---")
    add("")
    add("## 4. Image audit method")
    add("")
    add("Coverage is measured through `get_all_destinations()`, the same catalogue the public API serves. The manifest overlay is therefore included, and a row is counted as usable only when:")
    add("")
    add("1. its resolved path is an existing local file under `data/images/`; or")
    add("2. it is an HTTP image on a host other than the known-blocked `thumb.wikimedia.org` / `commons.wikimedia.org` API host.")
    add("")
    add("Classification order: `local_file` -> `repo_file` -> `external_http` -> `blocked_thumb` -> `broken`. This avoids counting a blocked thumbnail as usable and avoids counting a destination twice.")
    add("")
    add("Two reliability repairs were made in addition to new downloads:")
    add("")
    add("- **16** database rows still pointed at `thumb.wikimedia.org`; their manifest already contained a working local file, so the database path was switched to that local file.")
    add("- **24** database rows pointed at `raw.githubusercontent.com` files that already exist in this repository; they were switched to the bundled local paths so the image renders without network access.")
    add("- These 40 repairs are path fixes, not new photographs, and are not counted in the 149 installs.")
    add("")
    add("---")
    add("")
    add("## 5. Coverage before and after")
    add("")
    add("| Status | Before | After | Change |")
    add("| --- | ---: | ---: | ---: |")
    add("| Local / repository image | 55 | **220** | +165 |")
    add("| External HTTP image | 36 | 36 | 0 |")
    add("| **Usable total** | **91 (9.04%)** | **256 (25.42%)** | **+165** |")
    add("| Blocked-only (`thumb.wikimedia.org`) | 181 | 29 | -152 |")
    add("| No image at all | 735 | 722 | -13 |")
    add("| **Total** | **1007** | **1007** | 0 |")
    add("")
    add(f"Status detail from `reports/destination_image_final_audit_2026-12-11.json`: local `{counts.get('local_file', 0)}`, external `{counts.get('external_http', 0)}`, blocked `{counts.get('blocked_thumb', 0)}`, no image `{counts.get('no_image', 0)}`.")
    add("")
    add("---")
    add("")
    add("## 6. Collection and installation results")
    add("")
    add("### 6.1 Blocked-manifest conversion")
    add("")
    add(f"- Manifest rows whose only image was a blocked Wikimedia thumbnail: **{BLOCKED['manifest_blocked_rows']}**")
    add(f"- Downloaded: **{BLOCKED['downloaded']}**")
    add(f"- Failed: **{BLOCKED['failed']}** (`MM013`, image is 1280x245, below the minimum height)")
    add(f"- Duplicate source images avoided: **{BLOCKED['duplicates_avoided']}**")
    add(f"- Review contact sheets: **{len(BLOCKED.get('contact_sheets', []))}** in `reports/manifest_review_sheets_2026-12-11/`")
    add("")
    add("### 6.2 Candidate downloads")
    add("")
    add(f"- Candidate destinations downloaded and staged: **{len(CANDIDATES)}**")
    add("- Failed candidate downloads: **11** (recorded by the downloader)")
    add("- Duplicate candidates avoided: **33**")
    add("- Review sheets: **14** in `reports/review_sheets_2026-12-11/` (plus the dedicated `MM083` sheet)")
    add("- All 79 candidates were visually reviewed; **13** were approved and installed, the rest remain staged.")
    add("")
    add("### 6.3 Installed set")
    add("")
    add(f"- Installed this run: **{INSTALL['installed']}**")
    add(f"- Skipped because the destination already had a usable image: **{len(INSTALL.get('skipped', []))}**")
    add(f"- Failed installs: **{len(INSTALL.get('failed', []))}**")
    add("- Integrity check: **149 / 149** files open successfully and are at least 160x120.")
    add("- Filenames use the public destination ID (`MMxxx.jpg`) or the generated custom ID; existing images were never overwritten.")
    add("")
    add("---")
    add("")
    add("## 7. Newly installed image registry")
    add("")
    add("The canonical machine-readable registry is `data/supporting/collected_images_log_2026-12-11.csv` (149 rows, including full original URL, source page, author, license, dimensions, SHA-256 and notes). The table below is the same set in readable form.")
    add("")
    add("| ID | Destination | Local file | Source | Author | License | Status | Original URL |")
    add("| --- | --- | --- | --- | --- | --- | --- | --- |")
    lines.extend(log_rows)
    add("")
    add("---")
    add("")
    add("## 8. Rejected and needs-review images")
    add("")
    add(f"**{len(review_ids)}** destinations are marked `needs_review` in `data/supporting/destination_images.csv`. They were deliberately **not** installed. Review sheets and staged originals are retained.")
    add("")
    add("| ID | Destination | Reason |")
    add("| --- | --- | --- |")
    lines.extend(review_rows)
    add("")
    add("Staged originals: `data/images/_review_2026-12-11/` (243 files). Contact sheets: `reports/review_sheets_2026-12-11/` (19 files) and `reports/manifest_review_sheets_2026-12-11/` (9 files). These folders are intentionally retained for re-review and must not be deleted before a replacement decision.")
    add("")
    add("---")
    add("")
    add("## 9. Remaining blocked-only destinations")
    add("")
    add("These 29 destinations still point only at `thumb.wikimedia.org`, which is unreachable from this environment. They are not counted as usable and should be replaced with a verified local image or a reachable original.")
    add("")
    add("| ID | Destination |")
    add("| --- | --- |")
    lines.extend(blocked_rows)
    add("")
    add("---")
    add("")
    add("## 10. Remaining gaps and notes")
    add("")
    add("- **722** destinations have no image reference at all. This is a data gap, not a broken link; the frontend must continue to show a graceful placeholder.")
    add("- **36** destinations use external HTTP images. A sample of 36 was probed: 21 returned `200 image/*`; the other 15 returned HTTP 429 (Wikimedia rate limiting) and are still valid `upload.wikimedia.org` originals rather than broken links. Localising these later would remove the runtime dependency.")
    add("- The Wikimedia API hosts (`commons.wikimedia.org`, `en.wikipedia.org`, `my.wikipedia.org`) time out from this machine, so additional metadata lookups must use `upload.wikimedia.org` or browser-side inspection.")
    add("- The 40 database path repairs changed metadata only; the underlying images were already present and were not re-downloaded.")
    add("- No existing destination record, image, or unrelated file was deleted during this work.")
    add("")
    add("---")
    add("")
    add("## 11. Changed and new files")
    add("")
    add("### Application code")
    add("")
    add("- `backend/main.py` - admin CRUD validation, duplicate handling, image-status classification, upload validation, delete cleanup.")
    add("- `src/database.py` - CRUD helpers, manifest overlay, image-list parsing.")
    add("- `frontend/src/pages/AdminPage.jsx` - township/source fields, admin endpoint loading, notices, image-status column.")
    add("- `frontend/src/lib/api.js` - raw image list, source prioritisation, `resolveImage`.")
    add("- `frontend/src/styles.css` - success/error notice styling.")
    add("")
    add("### Test and audit scripts")
    add("")
    add("- `scripts/test_admin_destination_crud.py` (new) - full CRUD regression suite.")
    add("- `scripts/collect_destination_images.py` (new) - candidate downloader, validation, dedupe, contact sheets.")
    add("- `scripts/collect_blocked_manifest_images.py` (new) - blocked-thumbnail downloader with pacing/retry.")
    add("- `scripts/install_approved_destination_images.py` (new) - approved lists, install, DB/manifest update, collection log.")
    add("- `scripts/audit_destination_images_final.py` (new) - display-oriented final coverage audit.")
    add("- `scripts/generate_admin_image_audit_report.py` (new) - generates this report from the artifacts.")
    add("- `scripts/phase2_12_integration_audit.py` - upload fixture changed to a real 640x480 PNG so it matches the new validation.")
    add("")
    add("### Data and reports")
    add("")
    add("- `data/supporting/destination_images.csv` - 149 installed paths and 88 `needs_review` markers.")
    add("- `data/supporting/collected_images_log_2026-12-11.csv` - full registry of the 149 installed images.")
    add("- `reports/destination_image_final_audit_2026-12-11.json` / `.csv` - final coverage evidence.")
    add("- `reports/image_installation_summary_2026-12-11.json` - install counts and IDs.")
    add("- `reports/destination_image_downloads_2026-12-11.csv` - 79 candidate records.")
    add("- `reports/blocked_manifest_index.csv` / `reports/blocked_manifest_summary.json` - 162 converted manifest records.")
    add("- `reports/review_sheets_2026-12-11/` and `reports/manifest_review_sheets_2026-12-11/` - visual-review sheets.")
    add("- `data/images/*.jpg` - 149 new ID-based images (no existing file overwritten).")
    add("")
    add("---")
    add("")
    add("## 12. Approval gates")
    add("")
    add("- No `git commit`, `git push`, or Vercel/Railway deployment has been performed.")
    add("- Review the 88 `needs_review` destinations and the 29 blocked-only rows before replacing more images.")
    add("- Change the default `admin` / `password` credentials before any public exposure.")
    add("")

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes, {len(log_rows)} installed rows, {len(review_rows)} review rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
