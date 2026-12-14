# Source-backed destination enrichment workflow

## Current baseline

The destination catalogue contains 1,007 records. Structural completeness is not the same as factual verification: the 2026-12-09 catalogue audit flagged extensive template-generated text and proxy coordinates. The research pilot is therefore maintained separately from the main CSV.

## Research overlay

File: `data/research/destination_source_verified_pilot.csv`

Each row is linked by the existing `destination_id`. The overlay separates:
- destination-specific verified description and historical context;
- distinctive features, activities, visitor interests and structured activity tags;
- source URLs, verification date and explicit limitations;
- image status and local image target path;
- verification status, including pending review.

The current pilot covers selected destinations in Yangon, Mandalay, Bagan, Naypyidaw and Taunggyi. The first two source-backed batches have now been merged into the main catalogue for 18 existing destination IDs. It is a first researched batch, not full verification of all 1,007 destinations.

## Safe validation and merge

Run from the repository root:

```bash
python scripts/audit_verified_destination_enrichment.py
python scripts/merge_verified_destination_enrichment.py --dry-run
```

Review `reports/verified_destination_enrichment_audit.json` and `reports/verified_destination_enrichment_merge.json`. The merge is dry-run by default. After reviewing the planned IDs and fields, apply it with:

```bash
python scripts/merge_verified_destination_enrichment.py --apply
python scripts/audit_destination_catalogue_quality.py
```

The merge updates descriptive and content fields only for rows whose verification status starts with `source-backed`. The applied batches updated 18 rows: MM001–MM005, MM020, MM022, MM024, MM028–MM033, MM076, MM197, MM331 and MM1004. Pending rows such as the Taunggyi Sulamuni Pagoda (MM1006) remain unchanged. The merge does not overwrite coordinates, seasonal fields, fees, opening hours, current access, or safety status.

## Evidence and limits

- Official Ministry of Hotels and Tourism regional pages support Yangon and Mandalay place descriptions and broad regional context.
- UNESCO supports Bagan's property-level heritage context; this does not verify every detail of each individual temple.
- The Department of Archaeology and National Museum portal provides institutional facts for the National Museum (Naypyidaw) and Cultural Museum (Taunggyi).
- The Department of Archaeology and National Museum portal provides the Bagan Archaeological Museum's history, location and exhibition-room details.
- Official reporting provides limited construction and repair context for Uppatasanti Pagoda. A report of earthquake damage and planned repairs is not evidence that repairs are complete or that current access is unrestricted.
- Existing catalogue coordinates remain unverified attraction-level points unless a separate geospatial source confirms them.
- Fees, opening hours, access, safety, transport schedules and current conditions must be checked from current authoritative sources before being presented as live facts.

## Next research batches

Continue with the remaining priority destinations city by city. For each batch, verify the exact attraction identity and locality, research unique descriptions and activities, record primary source URLs, then separately verify coordinates and image licenses. Do not bulk-generate factual prose to make coverage percentages look complete.


## December 14, 2026 — Shan State research batch

Five additional existing catalogue IDs were researched against official Ministry
of Hotels and Tourism material and added to the research overlay:

- MM046 — Inle Lake
- MM047 — Phaung Daw Oo Pagoda
- MM049 — Indein Pagoda Complex
- MM051 — Pindaya Caves
- MM242 — Panlaung-Pyadalin Cave Wildlife Sanctuary

The batch uses the Ministry's Shan State regional page, ecotourism pages,
Phaung Daw Oo festival page and Inle brochure. The overlay records the exact
source URLs and distinguishes property/region-level context from attraction-
specific facts. Existing coordinates are not independently verified and are
not changed. No fees, hours, live access, safety status or transport schedules
are promoted as verified.

The five records were applied to the main catalogue on the
work/ai-presentation-finalization branch after the merge logic identified
exactly MM046, MM047, MM049, MM051 and MM242 as changed rows. The merge updated
13 descriptive/provenance fields per row and protected coordinates, season,
fees, opening hours, current access and safety fields. The next CI run rebuilds
preprocessing, trains the Autoencoder, regenerates embeddings, and evaluates
those artifacts against the exact 1,007-row catalogue. Production data and
persistent volumes are not modified by this repository-side rebuild.
