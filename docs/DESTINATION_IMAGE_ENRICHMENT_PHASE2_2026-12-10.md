# Destination Image Enrichment — Phase 2 & 3 Report

**Project:** SmartDestinationApp (Myanmar tourist destination recommender)
**Date:** 2026-12-10
**Scope:** Destination image audit & enrichment **only**. No application source code, frontend, backend, API, database schema, AI models, recommendation logic, or configuration files were modified.
**Companion document:** `docs/DESTINATION_IMAGE_AUDIT_PHASE1_2026-12-10.md` (Phase 1 audit)

---

## 1. What changed

| Item | Value |
|---|---|
| Manifest file | `data/supporting/destination_images.csv` |
| Rows in manifest / destinations | 1,007 (1:1 with the catalogue) |
| Destinations that **already had an image** (untouched) | 241 |
| Images **added** by this task | **23** |
| Destinations with an image now | 264 |
| Destinations still without an image | 743 |
| Broken repository image references | 0 |
| Source code / config files changed | **none** |

New files were written only under `data/images/<destination_id>/`. The manifest `image_path`, `source_url`, `photographer`, `license`, `attribution`, `is_primary`, `image_status`, `verification_status` and `notes` columns were filled **only for the 23 destinations that previously had an empty `image_path`**. Every pre-existing valid image was preserved (no overwrite, no duplicate).

---

## 2. Method

1. **Full catalogue ↔ manifest mapping** (1,007 IDs), confirming which destinations had a valid image and which had an empty/broken `image_path`.
2. **Candidate discovery** against the **Wikimedia Commons MediaWiki API** (`commons.wikimedia.org/w/api.php`) using destination name, town/area and region, plus Commons category-name discovery (`list=search` in the Category namespace → `generator=categorymembers`). A global request pacer was used to respect rate limits.
3. **License filtering** — only CC0, CC BY, CC BY-SA and Public-Domain files were kept; author/license were read from each file's `extmetadata`.
4. **Relevance scoring** — token overlap between the destination name and the file title / description / categories, plus exact-title and exact-category bonuses.
5. **Human visual verification** — every candidate selected for installation was opened and inspected before install. Files whose identity did not clearly match the destination were rejected.
6. **Install** — only visually-verified files were copied into `data/images/<id>/<slug>_<hash>.<ext>` and recorded in the manifest with full provenance.

**Recall check:** of 743 still-missing destinations, **715 returned no relevant Commons file at all**. Spot re-searching confirmed the "hits" were text-search false positives (book/gazetteer PDFs, numeric-code files), i.e. these places genuinely have no freely-licensed photograph on Commons.

---

## 3. Images added (23)

All are real photographs of the actual destination, with the license and author read from the Commons file page. Local files were normalised to ≈1280 px wide.

| ID | Destination | Local file | Author | License | Commons source page |
|----|-------------|-----------|--------|---------|---------------------|
| MM082 | Bodhi Tataung (1,000 Bodhi Trees) | bodhi_tataung_1_000_bodhi_trees_b1c061df0c.jpg | LBM1948 | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Laykyun_Setkyar_28.jpg |
| MM083 | Laykyun Sekkya Buddha | laykyun_sekkya_buddha_8b36875a22.jpg | Gerd Eichmann | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Monywa-Po_Khaung-04-stehender_Buddha-Bodhi_Tataung-gje.jpg |
| MM087 | Kyaikmaraw Pagoda | kyaikmaraw_pagoda_d663aeab7b.jpg | Paingpeace | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Kyaikmaraw_Buddha_Image.jpg |
| MM095 | Taungthaman Lake | taungthaman_lake_b2c02bd726.jpg | Photo Dharma | CC BY 2.0 | https://commons.wikimedia.org/wiki/File:001_Boat_Scene_(8956752112).jpg |
| MM1001 | Kyauktawgyi Pagoda | kyauktawgyi_pagoda_88d67080c4.jpg | Christophe95 | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Kyauktawgyi_Pagoda_04.jpg |
| MM1002 | Thatta Thattaha Maha Bawdi Pagoda | thatta_thattaha_maha_bawdi_pagoda_5ab5b8e743.jpg | Alinyoung | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Nay_Pyi_Taw_.jpg |
| MM106 | National Races Village | national_races_village_c92dfe7e8e.jpg | Thettoe | CC BY-SA 3.0 | https://commons.wikimedia.org/wiki/File:A_Buddhist_Altar_at_Tai_Yin_Thar_Kyay_Ywar_(Yangon)_by_TT.JPG |
| MM112 | Yangon Circular Train Route | yangon_circular_train_route_f556c06648.jpg | mohigan | CC BY-SA 3.0 | https://commons.wikimedia.org/wiki/File:South_Okkalapa,_Yangon_MMR013011701,_Myanmar_(Burma)_-_panoramio.jpg |
| MM114 | Yele Pagoda | yele_pagoda_747d986bb5.jpg | Paingpeace | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Kyaikkhami_Yele_Pagoda_Buddha_Homage.jpg |
| MM132 | Lampi Marine National Park | lampi_island_river_cbbf252f35.jpg | LawrieM | Public domain | https://commons.wikimedia.org/wiki/File:Lampis_Island_River.JPG |
| MM141 | Maha Gandhayon Monastery | maha_gandhayon_monastery_8dec9dfeaf.jpg | LBM1948 | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Amarapura,_Maha_Gandha_Yon_14.jpg |
| MM145 | Mandalay Marionettes Theatre | mandalay_marionettes_theatre_a4109d2bf1.jpg | Nina R | CC BY 2.0 | https://commons.wikimedia.org/wiki/File:Mandalay,_Myanmar_(50510297238).jpg |
| MM153 | Alaungdaw Kathapa National Park | alaungdaw_kathapa_9e846a981c.jpg | Aung Myint Htwe | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Ahlongtawkatapha.jpg |
| MM164 | Myitsone Confluence | myitsone_confluence_bbc5e7731f.jpg | Thawng | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Myit_Sone.jpg |
| MM233 | Naypyidaw Gem Museum | naypyidaw_gem_museum_dfdfaa4d13.jpg | Tetsuya Kitahata | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Gems_Museum_Naypyitaw_001.jpg |
| MM303 | Kandawgyi Karaweik Palace | kandawgyi_karaweik_palace_a7ff685cb3.jpg | Vyacheslav Argenberg | CC BY 4.0 | https://commons.wikimedia.org/wiki/File:Yangon,_Karaweik_Hall,_Kandawgyi_Lake,_Myanmar.jpg |
| MM304 | Yangon Chinatown (19th Street) | yangon_chinatown_19th_street_213f446699.jpg | Yangonite | CC BY 3.0 | https://commons.wikimedia.org/wiki/File:Night_Market_in_Chinatown.JPG |
| MM370 | Settawya Pagoda (Mingun) | settawya_pagoda_mingun_660e73ea34.jpg | Stefan Fussan | CC BY-SA 3.0 | https://commons.wikimedia.org/wiki/File:Settawya_Pagode.jpg |
| MM378 | Hintha Gon Pagoda | hintha_gon_pagoda_03c1035b8d.jpg | ခင်မောင်မောင်လွင် | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Hin_Tha_Kone_Pagoda.jpg |
| MM379 | Kalyani Ordination Hall | kalyani_ordination_hall_8a9d04295c.jpg | Archaeological Survey of India | Public domain | https://commons.wikimedia.org/wiki/File:Kalyani_Sima.jpg |
| MM385 | Taungoo Myasigon Pagoda | taungoo_myasigon_pagoda_3f0d832261.jpg | Phyo WP | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Myazigon_Pagoda.jpg |
| MM398 | Linno Cave (Bat Cave) | linno_cave_bat_cave_3f57dcd42d.jpg | Christophe95 | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:Linno_Gu_from_Salwen_River.jpg |
| MM426 | Nyaung Oo Phee Island | nyaung_oo_phee_island_5a71df2a10.jpg | Neochaowalit | CC BY-SA 4.0 | https://commons.wikimedia.org/wiki/File:เกาะนาวโอพี.jpg |

Notes on individual entries:
- **MM082/MM083** are a deliberate content swap: the file named "Laykyun Setkyar" depicts the row of seated Buddhas (Bodhi Tataung) and vice-versa; each local file was assigned to the destination it actually shows.
- **MM379** uses a genuine late-19th-century survey photograph of the Maha Kalyani Sima (Bago); it is Public Domain and is tagged `Category:Kalyani Ordination Hall`.
- **MM132** uses a river scene that is tagged `Category:Mergui Archipelago` (the park's archipelago); identity as Lampi/Lampis Island is supported by the file description.
- **MM426**: the Commons file is titled with the Thai name for **Nyaung Oo Phee**; its English description says "Mackenzie Island", which is an **alternative name for the same island** (confirmed externally), so the identity is sound.

---

## 4. Reviewed but rejected (wrong or unusable — no image installed)

Candidates that surfaced but were rejected after inspection, with the reason recorded:

| ID | Destination | Reason rejected |
|----|-------------|-----------------|
| MM057 | (existing image) | Existing image is of **Syracuse, Italy** — wrong place (pre-existing issue, reported only). |
| MM103 | (existing image) | Existing image is the **New Delhi Secretariat** — wrong place (pre-existing issue, reported only). |
| MM094 | Minbu Mann Shwe Settaw Pagoda | Myathalon Pagoda (Magway) is a different pagoda. |
| MM126 | Pakokku Thanakha Market | Generic Pakokku town photos, not the thanakha market. |
| MM129 | Pathein Umbrella Workshops | Pathein city/bridge aerial, not the workshops. |
| MM1003 | White Elephants House | White House / Sri Lanka diplomatic baby-elephant photos. |
| MM1006 | Sulamuni Pagoda (Taunggyi) | Personal family snapshots with faces obscured by censorship boxes. |
| MM854 | Tedim Heritage Monastery | Portuguese Alcobaça monastery interior (author surname "Tedim" caused a false match). |
| MM309 | Twante Pottery Village | Twante series shows town scenery/an unrelated workshop, no pottery-making. |
| MM428 | Victoria Point (Kawthaung) | Candidates show a Kawthaung border footbridge and immigration checkpoint, not the Victoria Point landmark. |
| MM268 | Bhamo Old Town | 1886 Illustrated London News engravings, not usable photographs. |
| MM390 | Mon Cultural Museum | Japanese sword-mounting museum photo. |
| MM243 | Natmataung National Park | A bird-species photo, not a park scene. |
| MM423 | San Maria Bay | Italian church fresco / Santa Maria airport photos. |
| MM251 | Kandawgyi Nature Park | Cave photo belongs to a different Kandawgyi (Pyin Oo Lwin); the Yangon lake image is already used for MM005. |
| MM429 | Naypyidaw Pagoda Museum | Bagan pagoda-model museum photo, not the Naypyidaw Pagoda Museum. |
| MM085 | Shwe Ba Taung | Only ISS Earth-orbit images matched. |
| MM089 / MM119 | Sri Ksetra Zone / Thayekhittaya Museum | Pyay town images (bridge, another pagoda, university), not the archaeological site/museum. |
| MM110 | Swe Taw Myat Pagoda | Unrelated matches (signatures, a dessert photo). |
| MM113 | Kyaik Hmaw Wun Pagoda | Thanlyin town/road and a Portuguese church, not the pagoda. |
| MM115 | Moeyungyi Wetland Sanctuary | Bird-species photos taken at the wetland, not a wetland/sanctuary scene. |
| MM118 | Beikthano Archaeological Zone | "Kandawgyi Lake, Taungdwingyi", not Beikthano. |
| MM123 | Aunglan Riverside | Unrelated (fashion shop, ISS Earth views). |
| MM134 | Hainggyi Island | Only ISS Earth-orbit images matched. |
| MM170 | Hponkanrazi Wildlife Sanctuary | Research figure "Habitat of Oreoglanis hponkanensis". |
| MM190 | Thandwe Old Town | "Sandoway, late 1800s" is an artist rendition (drawing), not a photograph. |
| MM260 | Mogok Gems Market | Mineral-specimen photos from Mogok, not the market. |
| MM366 | Soon U Ponya Shin Pagoda | A bridge view taken *from* the pagoda, not of the pagoda. |
| MM830 | Lewe Heritage Monastery | A Polish monastery in Bydgoszcz ("Lewe" matched Polish text). |

---

## 5. Unresolved destinations

**743 destinations remain without an image.** These are overwhelmingly very specific local spots (e.g. "Mogok Myoma Central Market", "Myeik Old Town", "Bagan Hilltop Viewpoint", "Kinpun Shwezigon Pagoda", "Mawlamyine Myoma Central Market") for which **no freely-licensed photograph of the actual place exists on Wikimedia Commons**. 715 of them returned **no relevant Commons file at all**; the remainder had only cross-checks above. In keeping with the stated priority — *accurate destination-specific photography, not filling every empty slot* — no generic, look-alike or non-destination image was used.

---

## 6. Phase 3 verification results

- **23/23** added files exist on disk under `data/images/<id>/`. ✅
- **23/23** open successfully as valid images (Pillow decode + full load). ✅
- **23/23** have a recorded source page, author and license in the manifest. ✅
- **23/23** were visually confirmed to depict the intended destination before install. ✅
- **0** broken repository references; **0** pre-existing valid images overwritten or duplicated. ✅
- Application read path (`src/database.py`) overlays the manifest `image_path` at read time, so the new images take effect without any database re-import or code change. ✅

---

## 7. License & identity concerns (reported separately, not acted on)

Per the "missing only" scope, the following pre-existing issues were **not modified**, only recorded:

1. **Wrong existing images:** `MM057` shows Syracuse (Italy) and `MM103` shows the New Delhi Secretariat — both are unrelated to their destinations and should be reviewed separately.
2. **22 destinations** have an image but **no attribution/author** recorded in the manifest; license compliance for those rows should be reviewed separately.
3. **Historic photograph:** `MM379` (Kalyani Ordination Hall) is a 19th-century Public-Domain survey photograph — accurate but not modern; replace if a contemporary photo becomes available.
4. All newly added images are **CC0 / CC BY / CC BY-SA / Public Domain**. CC BY and CC BY-SA require **attribution**; the required author/license/source is stored in the manifest (`photographer`, `license`, `attribution`, `source_url`) and should be surfaced wherever the image is displayed.

---

## 8. Files touched

- Modified: `data/supporting/destination_images.csv` (23 previously-empty `image_path` rows filled; all other rows unchanged).
- Added: `data/images/<id>/<file>` for the 23 IDs listed in §3.
- No source, component, API, schema, model, recommendation-logic or config file was created or modified.
