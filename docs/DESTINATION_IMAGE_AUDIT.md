# Destination Image Candidate Audit

The Wikimedia collector produces search candidates, not verified destination photographs. Run the text-based triage after collecting candidates:

```bash
python scripts/audit_destination_image_candidates.py
```

Output: `data/supporting/destination_image_review.csv`.

The audit compares the destination name and town/area against the Commons file title and image description. It flags weak text matches and possible conflicting town/area names. This is a practical shortlist for the academic demo; it does not inspect image pixels, confirm the exact landmark, or certify the license.

Status meanings:

- `likely_relevant_visual_check_still_required`: Strong text match and no detected location conflict. Quickly open the Commons file page and inspect the image before use.
- `manual_relevance_review`: Partial name/area match. Inspect before use.
- `location_conflict_manual_review`: A different catalogue town/area appears in the title/description. Do not auto-use.
- `low_text_match_do_not_auto_use`: Weak text match. Exclude unless manually confirmed.

The script deliberately keeps `approved_for_app=0` for every row. A title/description match is not proof that the image depicts the exact attraction. Keep the Commons file page, author/credit, license and license URL with every image used in the demo. Follow the stated license conditions, including attribution and ShareAlike where applicable.

After reviewing the shortlist, copy only selected rows into `data/supporting/destination_images.csv` and set `image_status=collected` and `verification_status=demo_reviewed`. Keep unselected candidates in the review CSV for traceability. Do not rerun the supporting dataset builder after curating the manifest unless you have backed up your changes; the builder resets the image manifest.
