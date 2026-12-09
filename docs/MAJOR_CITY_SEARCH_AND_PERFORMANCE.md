# Major-city coverage and search performance

## Dataset supplement
The enriched destination CSV now includes additional named attractions for Mandalay, Naypyidaw, and Taunggyi. Supplemental records are marked with `source_group=curated_major_city_supplement`. Their coordinates are approximate city/locality proxies, not surveyed attraction entrances. Current fees, opening hours, access, and safety details are intentionally not asserted.

The place identities are informed by Myanmar Ministry of Hotels and Tourism destination pages, the Department of Archaeology and National Museum's Taunggyi Cultural Museum page, and regional tourism references. Review the source notes in each CSV row before treating coordinates or operating details as verified.

## City-scoped search
A region is not a city. Mandalay city queries must be scoped to `town_or_area=Mandalay`; Bagan, Nyaung-U, Pyin Oo Lwin, Amarapura, and Inwa remain separate places even when some belong to Mandalay Region. Similar explicit city scopes are applied for Yangon, Naypyidaw, Taunggyi, and Bagan.

After pulling changes and updating the SQLite database, run:

```bash
python src/import_dataset.py
python scripts/audit_city_search.py
python scripts/audit_recommendation_quality.py --k 5
```

## Search latency
The multilingual Sentence Transformer is now opt-in rather than loading automatically on every Streamlit cold start. The cached TF-IDF catalogue and Autoencoder similarity path remain available. To opt in to semantic search, set `SMARTDESTINATION_SEMANTIC_SEARCH=1`; to preload it at app startup, also set `SMARTDESTINATION_PRELOAD_SEMANTIC_MODEL=1`. The default is the faster TF-IDF fallback.
