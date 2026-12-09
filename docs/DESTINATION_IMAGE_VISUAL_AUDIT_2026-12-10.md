# Destination image visual audit — 2026-12-10

## Scope

Reviewed the five existing local JPEG assets referenced by the first five Yangon records in `data/supporting/destination_images.csv`. Each file was fetched from the repository and inspected as an image; the corresponding Wikimedia Commons file page was checked for subject, author and license metadata.

## Results

| Destination ID | Destination | Local asset | Visual result | Commons credit |
|---|---|---|---|---|
| MM001 | Shwedagon Pagoda | `data/images/MM001/shwedagon_pagoda_bfce0e0ec2.jpg` | Match: Shwedagon Pagoda | Jakub Hałun — CC BY-SA 4.0 |
| MM002 | Sule Pagoda | Existing binary retained in repository but removed from active manifest | Mismatch suspected from the actual stored pixels; do not display until replaced with a verified Sule photograph | Candidate Commons page names Sule Pagoda; Jakub Hałun — CC BY-SA 4.0 |
| MM003 | Chaukhtatgyi Buddha Temple | `data/images/MM003/chaukhtatgyi_buddha_temple_896c9273f0.jpg` | Match: large reclining Buddha image at Chaukhtatgyi | Ladybesttruthful — CC BY-SA 4.0 |
| MM004 | Botahtaung Pagoda | `data/images/MM004/botahtaung_pagoda_98b6e5bf77.jpg` | Match: Botahtaung Pagoda precinct | Jakub Hałun — CC BY-SA 4.0 |
| MM005 | Kandawgyi Lake | `data/images/MM005/kandawgyi_lake_fdc09e69cf.jpg` | Match: Kandawgyi Lake and its lakeside landmark | Marcin Konsek — CC BY-SA 4.0 |

## Corrections

- The four matching assets are explicitly linked to their destination IDs in the source-backed research overlay.
- MM002 has been quarantined from the active image manifest. Its source page, author and license remain recorded, but its local binary must not be presented as a confirmed Sule Pagoda image until replaced.
- No new image binary was downloaded in this audit. The four confirmed files were already present in the repository; the MM002 replacement remains pending.

## License and attribution policy

Keep the original Commons file page and author with every local copy. CC BY-SA 4.0 requires appropriate credit, a license link, and indication of changes; adaptations must be shared under the same or a compatible license. The app should not imply endorsement by the photographer.

## Sources checked

- https://commons.wikimedia.org/wiki/File:20160813_Shwedagon_Pagoda_9949_DxO.jpg
- https://commons.wikimedia.org/wiki/File:20160815_Sule_Pagoda_Yangon_0307.jpg
- https://commons.wikimedia.org/wiki/File:Founder_of_Chaukhtatgyi_Buddha_Temple,_Yangon.jpg
- https://commons.wikimedia.org/wiki/File:20160812_Botahtaung_Pagoda_Yangon_9736_DxO.jpg
- https://commons.wikimedia.org/wiki/File:2016_Rangun,_Jezioro_Kandawgyi_(02).jpg
- https://creativecommons.org/licenses/by-sa/4.0/
