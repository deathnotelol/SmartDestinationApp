# Destination Image Candidate Audit

Destination image collection is a candidate-generation workflow, not automatic image approval. Candidate titles, descriptions, location and license metadata must be checked before public use.

## Conservative demo image selection

The candidate collector may return broad or ambiguous matches. The manifest builder therefore does **not** select every candidate with a usable URL and license metadata.

A candidate is eligible for automatic shortlisting only when all of these checks pass:

- relevance audit status is `likely_relevant_visual_check_still_required`;
- destination-name text match score is at least `0.80`;
- no conflicting catalogue area is detected;
- the file title has a static raster image extension (`.jpg`, `.jpeg`, `.png`, or `.webp`);
- image URL, source landing page, license name, and license URL are present; and
- preliminary license metadata status is `candidate_license_check_passed`.

This filter deliberately leaves broad township/region matches, weak text matches, video files, SVGs, and location-conflict candidates out of the app manifest. It is better to show no image than an image of the wrong place. The known-bad exclusions include MM007, MM010, MM029, MM187, MM272, MM326 and MM794. These are excluded because their candidate titles/descriptions identify a different subject or landmark.

Passing these checks is still **not visual verification or legal approval**. Selected rows are marked `strong_text_match_visual_check_still_required`. Open each source page and inspect the actual image and license conditions before public redistribution.

## Why the Openverse search returned many zero-result rows

The 1,000-row catalogue contains 544 records labeled `expanded_regional_catalog`. Some are locality-prefixed variants such as `Hmawbi Shwezigon Pagoda`, `Insein Shwezigon Pagoda`, and `Mingaladon Shwezigon Pagoda`. These names can imply that the same landmark exists in several different townships. Searching the full name plus township is correctly restrictive, so Openverse returns zero for most of these variants. Relaxing the search to the landmark name alone would risk attaching a Bagan photograph of Shwezigon Pagoda to an unrelated township record.

For that reason, the Openverse collector now skips `expanded_regional_catalog` rows by default. It continues to search the curated destination records and preserves existing Commons/Openverse candidates. Use `--include-regional-catalog` only if you have independently verified that those rows represent real, distinct attractions.

## Openverse collection

The GitHub Actions workflow is configured for the remaining curated rows after the first 130 destinations already collected through Wikimedia Commons:

- Start index: `131`
- Limit: `326` (rows 131–456)
- Batch size: `50`
- Workers: `2`

Run **Actions → Collect destination images from Openverse → Run workflow**. The workflow processes each batch, audits candidates, updates the image manifest conservatively, and commits completed batches to `main`. If a run is interrupted, completed batches remain committed. Resume from the first uncompleted batch.

The collector searches up to eight results per destination and retains provider, source page, image URL, creator, license and attribution metadata. It checkpoints every ten successful requests locally and retries transient errors. A zero-result search is a successful search with no matching candidate; it is not itself an API error.

## Candidate relevance audit

Run:

```bash
python scripts/audit_destination_image_candidates.py
```

Output: `data/supporting/destination_image_review.csv`.

The audit compares destination names and town/area values against candidate titles and descriptions. It does not inspect image pixels, prove the exact landmark, or certify a license.

Status meanings:

- `likely_relevant_visual_check_still_required`: strong text match and no detected location conflict; inspect manually.
- `manual_relevance_review`: partial name/area match; inspect before use.
- `location_conflict_manual_review`: a conflicting catalogue area appears in the title/description.
- `low_text_match_do_not_auto_use`: weak text match; do not select automatically.

The audit keeps `approved_for_app=0`. The manifest builder selects at most one candidate per destination and applies the strong-match, no-location-conflict, static-image, and source/license metadata checks described above. Selection remains a shortlist only; selected entries are not visually verified.

Open the provider landing page, inspect the actual image, confirm the exact attraction and check the license conditions (including attribution and ShareAlike where applicable) before public redistribution. Openverse warns that license metadata may be inaccurate; its metadata filter is preliminary, not legal approval.

## Local commands

To collect one curated batch locally:

```bash
python scripts/collect_openverse_destination_image_candidates.py --start-index 131 --limit 50 --workers 2
python scripts/audit_destination_image_candidates.py
python scripts/build_destination_image_demo_manifest.py --start-index 131 --limit 50 --apply
```

The collector skips destinations that already have an image path and skips `expanded_regional_catalog` by default. To explicitly include that group, add `--include-regional-catalog`; do so only after verifying the destination records.

Do not force unrelated candidates into the manifest to reach 100% image coverage. Destinations without suitable images should remain `missing_needs_real_image`. Do not rerun the supporting dataset builder after curating the manifest unless the image manifest has been backed up.
