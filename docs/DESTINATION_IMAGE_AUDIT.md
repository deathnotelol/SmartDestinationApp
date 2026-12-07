# Destination Image Candidate Audit

The Wikimedia collector produces search candidates, not verified destination photographs. Run the text-based triage after collecting candidates:

```bash
python scripts/audit_destination_image_candidates.py
```

Output: `data/supporting/destination_image_review.csv`.

The audit compares the destination name and town/area against the Commons file title and image description. It flags weak text matches and possible conflicting town/area names. This is a practical shortlist for the academic demo; it does not inspect image pixels, confirm the exact landmark, or certify the license.

Status meanings:

- `likely_relevant_visual_check_still_required`: Strong text match and no detected location conflict. This is a shortlist only, not visual verification.
- `manual_relevance_review`: Partial name/area match. Inspect before use.
- `location_conflict_manual_review`: A different catalogue town/area appears in the title/description. Exclude from automatic selection.
- `low_text_match_do_not_auto_use`: Weak text match. Exclude from automatic selection.

The audit deliberately keeps `approved_for_app=0` for every row. A title/description match is not proof that the image depicts the exact attraction. Keep the Commons file page, author/credit, license and license URL with every image used in the demo. Follow the stated license conditions, including attribution and ShareAlike where applicable.

## Build a conservative demo manifest

The helper selects at most one candidate for each of the first 30 destinations in the existing manifest. It only selects rows with a strong text-triage status, no detected location conflict, an image URL, a Commons file page, and license metadata that passed the collector's preliminary metadata filter.

Preview first:

```bash
python scripts/build_destination_image_demo_manifest.py --limit 30
```

Apply the selected rows:

```bash
python scripts/build_destination_image_demo_manifest.py --limit 30 --apply
```

The script updates `data/supporting/destination_images.csv` and writes the selected-candidate audit to `data/supporting/destination_image_demo_selection.csv`. It retains the image URL, Commons file page URL, author/credit, license and license URL. The image URL is stored in `image_path`, which the app's image helper can display.

Selected rows use `image_status=candidate_selected` and `verification_status=automated_text_triage_only_not_visual_verified`. These labels are intentional: the script does not inspect image pixels. Open the Commons file page and inspect the actual image before treating it as visually verified or redistributing it. The collector's `candidate_license_check_passed` is a preliminary metadata filter, not legal approval.

The script leaves destinations without an eligible candidate unchanged. It does not auto-select the 16 location-conflict candidates, the partial matches, or low-text-match candidates. Keep the review and selection CSVs for traceability.

Do not rerun the supporting dataset builder after curating the manifest unless you have backed up your changes; the builder resets the image manifest.


## Destination-specific exclusions

The demo manifest builder deliberately excludes three weak hero-image candidates from the first 30 destinations: MM007 National Museum of Myanmar (the candidate is a museum exhibit object rather than a destination view), MM010 Kyaik Than Lan Pagoda (the candidate is Mawlamyine Prison), and MM029 Mandalay Hill (the candidate title identifies a stray cat). These destinations remain marked `missing_needs_real_image` until a suitable image is selected. The builder clears stale image fields for every destination in the requested range before rebuilding, so rerunning it cannot silently retain an earlier unsuitable selection.
