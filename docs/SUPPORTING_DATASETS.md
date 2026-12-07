# Supporting Datasets — Hotels, Restaurants, Transport, Images & Knowledge Base

**Status:** Initial destination-linked dataset build  
**Base dataset:** \`data/myanmar_1000_tourist_destinations_enriched.csv\`  
**Builder:** \`scripts/build_supporting_datasets.py\`

## Design principles

The supporting datasets are designed for the current 1,000-destination catalogue, not as unrelated national directories. However, a real hotel or restaurant is associated with a town/area, not asserted to be beside one specific attraction.

1. Prefer identifiable real businesses with a source URL where a directory listing is available.
2. A directory listing does not prove that a business is currently open or accepting guests. Real-business rows use \`listed_not_live_verified\`.
5. Where a real hotel or restaurant could not be identified for a destination, a named synthetic demo profile is generated so the academic recommender has enough varied records for training and demonstration. These names are fictional and must not be presented as real businesses.
6. Synthetic demo profiles may contain generated price bands, facilities/cuisine labels and ratings. They are explicitly marked as synthetic and must only be used to demonstrate feature engineering, model training and ranking—not as factual travel advice. Review counts, exact addresses, coordinates, opening hours, routes, journey durations and fares remain blank unless sourced.
7. No fake visitor reviews are generated. A review template is provided for future consented or sourced reviews.
8. Destination image manifest rows are created for all 1,000 destinations, but image files are not fabricated. Add genuine images with source URL, photographer, license, and attribution.
9. FAQ entries are generated from existing destination CSV fields. They are dataset-derived information, not independent verification or visitor reviews.

## Generated files

Run the builder to create:

| File | Purpose |
|---|---|
| \`data/supporting/hotels.csv\` | Real directory-listed hotel leads plus clearly marked illustrative placeholders |
| \`data/supporting/restaurants.csv\` | Real directory-listed restaurant leads plus clearly marked illustrative placeholders |
| \`data/supporting/transportation.csv\` | Existing transport context linked to each destination; route facts intentionally blank |
| \`data/supporting/destination_images.csv\` | One image-manifest row for each destination |
| \`data/supporting/reviews_faq_knowledge_base.csv\` | Five destination FAQ entries per destination |
| \`data/supporting/visitor_reviews_template.csv\` | Empty schema for genuine reviews; no fabricated review content |

## Build

From the repository root:

\`\`\`bash
python scripts/build_supporting_datasets.py
\`\`\`

The script is idempotent: rerunning it rebuilds the CSV files from the current destination catalogue and the curated seed list.

## Initial real-business sources

Hotel directory leads:
- [ANJ Travel & Tour — Hotel Information](https://anjmyanmar.com/hotel-information/)
- [Myanmar Accommodations — All Hotels](https://www.mm-hotels.com/en/all-hotels/)
- [Navi Plus Travels — Hotels in Myanmar](https://www.naviplustravelmyanmar.com/hotels-in-myanmar/)
- [Myanmar Travel Information — Hotels](https://myanmartravelinformation.com/free-tour-info/hotels.html)

Restaurant directory leads:
- [MinGaLaBar Myanmar Restaurant — Official branches](https://www.mingalabarrestaurant.com/our-branches/)
- [Travelfish — Bagan restaurants](https://www.travelfish.org/eatandmeet/burma_myanmar/central_burma_myanmar/mandalay_region/bagan/eat)
- [QuartzMountain — Myanmar restaurants](https://quartzmountain.org/places/restaurants?destination=myanmar)

These sources support the existence/listing of the named leads only. They do not establish current operating status, current price, quality, or availability. Verify each record before presenting it as a current recommendation.

## Record status meanings

- \`directory_listed_real_business\`: A named business found in a directory/source; current operation not confirmed.
- \`illustrative_placeholder\`: Synthetic demonstration row; not a real-world business.
- \`dataset_derived_not_independently_verified\`: FAQ generated from existing destination CSV fields.
- \`missing_needs_real_image\`: Image has not yet been collected.
- \`unverified_no_route_or_fare_claim\`: Existing free-text transport context only; no route or fare claim.

## Important limitations

The supporting catalogue intentionally combines a small number of directory-listed leads with one synthetic demo profile per destination. Synthetic names and profile features provide enough variety to demonstrate preprocessing, feature encoding, model training, scoring and recommendation ranking for the academic project. They are not real-world listings. Keep real and synthetic records distinguishable through `record_type`, `verification_status` and `notes`; show a clear Demo/Synthetic label in the app and presentation. Real directory leads are associated at town/area level and are not verified attraction-level proximity. Do not claim real distance or live availability because business coordinates and verified route data are not supplied.
