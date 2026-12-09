# Geographic Mapping Audit

Run from the repository root:

```bash
python scripts/audit_geographic_mapping.py
```

Outputs:
- reports/geographic_mapping_audit.csv
- reports/geographic_unmatched_records.csv
- reports/geographic_mapping_audit.json

The first pilot pass maps only exact town_or_area aliases for Yangon, Mandalay, Bagan, Naypyidaw and Taunggyi, with a state/region cross-check. It does not infer a township from coordinates or from state/region. It does not modify the source dataset.

Official administrative reference:
- MIMU PCode Release 9.7 (January 2026): https://www.themimu.info/mm/place-codes
- MIMU GIS resources: https://www.themimu.info/gis-resources
- MIMU PCode 9.7 administrative-unit counts (January 2026): https://themimu.info/sites/themimu.info/files/documents/MIMU_PCodesMajorChangesbetweenVersion9.6and9.7_22Jan2026_0.pdf

Tourism / heritage reference:
- Ministry of Hotels and Tourism: https://tourism.gov.mm/
- UNESCO Bagan World Heritage property: https://whc.unesco.org/en/list/1588/

Internal project IDs are not official PCodes. Official PCode cells remain blank until the corresponding MIMU workbook rows are checked. Bagan Tourism Area, UNESCO property and UNESCO buffer zone are distinct geographic concepts.

## Pilot administrative coverage counts

The companion file data/geography/geographic_admin_coverage.csv records MIMU PCode 9.7 district/township counts for Yangon, Mandalay, Nay Pyi Taw and Shan (South). These are area-level counts, not a substitute for the row-level township PCode workbook. The exact township/district codes for Nyaung-U and Taunggyi remain to be copied from the workbook before being marked verified.
