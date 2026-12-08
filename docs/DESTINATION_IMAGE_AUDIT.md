# Destination Images — Simple 1,000-Place Workflow

The goal for this academic demo is to show a suitable photo for as many of the
1,000 destinations as possible. Prefer an exact attraction photo when Commons
has one. If it does not, a representative photo of the same attraction type is
acceptable: pagoda/temple destinations use pagoda or temple photos, beaches use
beach photos, lakes use lake photos, waterfalls use waterfall photos, and so
on. The photo does not have to show the exact named landmark when a suitable
same-type image is available.

## 1. Collect candidates for all destinations

The Wikimedia Commons collector searches in this order:

1. Exact destination name.
2. Town/area + attraction type + Myanmar.
3. Attraction type + category + Myanmar.
4. Category-level Myanmar search.

Run from the repository root:

```bash
python scripts/collect_destination_image_candidates.py --start-index 1 --limit 0 --candidates-per-destination 5 --delay 2
```

The collector saves source page, image URL, creator, license and attribution
metadata. It merges results by destination ID, so completed work is retained
when later batches are run. If a batch has API errors, rerun the affected row
range after the temporary rate limit clears.

For a smaller batch, use for example:

```bash
python scripts/collect_destination_image_candidates.py --start-index 1 --limit 100 --candidates-per-destination 5 --delay 2
```

## 2. Match photos by attraction type

Run:

```bash
python scripts/audit_destination_image_candidates.py
```

This labels candidates using destination-name, attraction-type and town/area
text. It is a practical text-based match, not a guarantee that the exact
landmark is pictured.

## 3. Fill the image manifest

Preview the number of selected and missing destinations:

```bash
python scripts/build_destination_image_demo_manifest.py --start-index 1 --limit 0
```

If the preview looks reasonable, write the selected images:

```bash
python scripts/build_destination_image_demo_manifest.py --start-index 1 --limit 0 --apply
```

The builder preserves existing images by default and fills destinations that
still have no image. To rebuild all rows, including existing images, add
`--replace-existing`.

Only static JPG, JPEG, PNG and WebP files with image URLs and source/license
metadata are selected. Each manifest row retains the Commons source page,
creator, license and attribution. The app reads
`data/supporting/destination_images.csv` and displays the image on destination
cards; no SQLite re-import is needed. Refresh the Streamlit app after updating
the manifest (the destination data cache may take up to 60 seconds to refresh).

## Important note

These are representative demo images selected by text metadata. Exact landmark
identity and the current validity of every license have not been independently
verified. Keep the source and attribution fields with every image, and do not
describe a generic same-type photo as a verified photograph of the exact site.
