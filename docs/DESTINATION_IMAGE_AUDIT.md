# Destination Images — Full Catalogue Workflow

The goal is to provide a suitable, source-attributed image for every destination
in the current catalogue (currently 1,007 records). Prefer an exact landmark
photo. If one is unavailable, a representative photo of the same attraction
type may be used when the candidate's text and locality are consistent with the
destination. Do not use a clearly unrelated image just to fill a slot.

## Automated GitHub Actions workflow

The GitHub Actions workflow
`.github/workflows/collect-destination-images.yml` is configured to process
the full catalogue from row 1 when manually dispatched (and when the workflow
file itself is updated on `main`). It works in resumable batches, collects
openly licensed candidates from Openverse, audits candidate relevance and
license metadata, updates the manifest, and commits each completed batch.

The workflow defaults are:
- Start row: 1
- Limit: 0 (all remaining catalogue rows)
- Batch size: 25 destinations per commit
- Concurrent requests: 2

To run it manually, open **GitHub → Actions → Collect destination images from
Openverse → Run workflow**, keep the default values, and start the run. If the
run is interrupted, rerun it with the first unprocessed row as `start_index`.
The workflow synchronizes the image manifest to the current destination CSV,
so newly added destination IDs are included as well.

## Local collection and review

Run from the repository root:

```bash
python scripts/collect_openverse_destination_image_candidates.py --start-index 1 --limit 0 --page-size 8 --workers 2 --retries 2 --timeout 25 --checkpoint-every 10
python scripts/audit_destination_image_candidates.py
python scripts/build_destination_image_demo_manifest.py --start-index 1 --limit 0
```

Preview first. To apply selected candidates:

```bash
python scripts/build_destination_image_demo_manifest.py --start-index 1 --limit 0 --apply
python scripts/audit_destination_image_coverage.py
```

The builder keeps existing image paths, adds manifest rows for every destination
in the main CSV, excludes obvious foreign/incidental results and rejects
candidates whose text conflicts with another catalogue locality. It retains
the image URL, original source page, photographer/author, license and
attribution. The app reads `data/supporting/destination_images.csv` at runtime;
a SQLite re-import is not required for manifest changes.

## Verification and limitations

Run:

```bash
python scripts/audit_destination_image_coverage.py
```

The audit reports the number of destinations with an image and complete
attribution, plus a CSV of missing/incomplete records. Add `--strict` to make
the command fail while any destination lacks an image or one of the required
attribution fields.

Automated text triage does not prove that image pixels depict the exact
landmark. Candidate-selected rows are explicitly labelled
`automated_text_match_not_visual_verified`; they must not be described as
manually verified. The workflow only selects candidates with compatible
license metadata and retains creator/source details so attribution can be
displayed and audited. If no suitable openly licensed candidate is found, the
destination remains without an image rather than receiving a misleading photo.

The frontend displays a neutral photo placeholder when no image is available.
