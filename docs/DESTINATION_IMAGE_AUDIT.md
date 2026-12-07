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

## Collect the remaining destinations in resumable batches

The collector supports a 1-based starting row and a batch size. It merges each successful batch into the existing candidate CSV rather than overwriting earlier work. If a destination request fails, that destination's previous candidate rows are retained. A successful search with zero results refreshes that destination to zero candidates.

The first 30 destinations were already collected. Continue with batches of 50:

```bash
python scripts/collect_destination_image_candidates.py --start-index 31 --limit 50 --candidates-per-destination 5 --delay 2
python scripts/collect_destination_image_candidates.py --start-index 81 --limit 50 --candidates-per-destination 5 --delay 2
```

Continue the same pattern (increase `--start-index` by 50 each time) through row 1000. The final batch can be shorter; for example, start at 981 with `--limit 50`. Use `--limit 0` to collect every remaining destination from the selected start row, but smaller batches are safer if an API interruption occurs.

Output: `data/supporting/destination_image_candidates.csv`. The collector waits 2 seconds between requests by default and retries transient Wikimedia rate-limit/server errors. Re-running a batch refreshes its successful destination rows without duplicating the same Commons file title.

After all desired batches have completed, run the audit once:

```bash
python scripts/audit_destination_image_candidates.py
```

## Build a conservative demo manifest by batch

The builder now supports the same 1-based batch range. It selects at most one candidate per destination, and only when the text triage is strong, no conflicting catalogue area was detected, and image/source/license metadata is present. This is still not visual verification or legal approval.

For example, preview and then apply the next 50 destinations:

```bash
python scripts/build_destination_image_demo_manifest.py --start-index 31 --limit 50
python scripts/build_destination_image_demo_manifest.py --start-index 31 --limit 50 --apply
```

Repeat for rows 81-130, 131-180, and so on until row 1000. The script updates only the requested range in `data/supporting/destination_images.csv`; earlier selected images remain in place. The selection audit CSV is merged across batches rather than being replaced each time.

Selected rows use `image_status=candidate_selected` and `verification_status=automated_text_triage_only_not_visual_verified`. These labels are intentional: the script does not inspect image pixels. Open the Commons file page and inspect the actual image before treating it as visually verified or redistributing it. The collector's `candidate_license_check_passed` is a preliminary metadata filter, not legal approval.

Destinations without eligible candidates remain `missing_needs_real_image`. Do not force unrelated candidates into the manifest just to reach 100% image coverage. Keep the review and selection CSVs for traceability.

Do not rerun the supporting dataset builder after curating the manifest unless you have backed up your changes; the builder resets the image manifest.


## Destination-specific exclusions

The demo manifest builder deliberately excludes three weak hero-image candidates from the first 30 destinations: MM007 National Museum of Myanmar (the candidate is a museum exhibit object rather than a destination view), MM010 Kyaik Than Lan Pagoda (the candidate is Mawlamyine Prison), and MM029 Mandalay Hill (the candidate title identifies a stray cat). These destinations remain marked `missing_needs_real_image` until a suitable image is selected. The builder clears stale image fields for every destination in the requested range before rebuilding, so rerunning it cannot silently retain an earlier unsuitable selection.
