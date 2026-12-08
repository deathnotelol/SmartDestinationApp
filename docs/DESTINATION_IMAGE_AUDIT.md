# Destination Image Candidate Audit

Destination image collection is a candidate-generation workflow, not automatic image approval. Candidate titles, descriptions, location and license metadata must be checked before public use.

## Faster broad-match demo image collection

The Openverse collector now tries the destination name first, then the township/area, then the region. It no longer requires the destination name, township and "Myanmar" to all appear in the same search query, and it does not restrict results to medium-sized items tagged as photographs. This is intended to reduce avoidable zero-result searches.

The manifest builder can select any candidate that has an image URL, source landing page and an allowed license metadata record, even when text relevance is weak or the image is from a broader area search. Such selections are explicitly marked `unverified_demo_image_not_exact_match`; they are illustrative demo images, not verified photos of the exact attraction. Do not describe them as exact landmark photographs. Existing known-bad exclusions remain in place.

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

The audit keeps `approved_for_app=0`. The manifest builder selects at most one candidate per destination and only when text matching and source/license metadata pass its conservative checks. Selected entries remain marked `automated_text_triage_only_not_visual_verified`.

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
