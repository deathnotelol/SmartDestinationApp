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

Tourism / heritage reference:
- Ministry of Hotels and Tourism: https://tourism.gov.mm/
- UNESCO Bagan World Heritage property: https://whc.unesco.org/en/list/1588/

Internal project IDs are not official PCodes. Official PCode cells remain blank until the corresponding MIMU workbook rows are checked. Bagan Tourism Area, UNESCO property and UNESCO buffer zone are distinct geographic concepts.
