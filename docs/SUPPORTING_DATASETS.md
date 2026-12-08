# Supporting Datasets — Hotels, Restaurants, Transport, Images & Knowledge Base

**Status:** Initial destination-linked dataset build  
**Base dataset:** `data/myanmar_1000_tourist_destinations_enriched.csv`  
**Builder:** `scripts/build_supporting_datasets.py`

## Design principles

The supporting datasets are designed for the current 1,000-destination catalogue, not as unrelated national directories. However, a real hotel or restaurant is associated with a town/area, not asserted to be beside one specific attraction.

1. Prefer identifiable real businesses with a source URL where a directory listing is available.
2. A directory listing does not prove that a business is currently open or accepting guests. Real-business rows use `listed_not_live_verified`.
3. Where a real hotel or restaurant could not be identified for a destination, a named synthetic demo profile is generated so the academic recommender has enough varied records for training and demonstration. These names are fictional and must not be presented as real businesses.
4. Synthetic demo profiles may contain generated price bands, facilities/cuisine labels and ratings. They are explicitly marked as synthetic and must only be used to demonstrate feature engineering, model training and ranking—not as factual travel advice. Review counts, exact addresses, coordinates, opening hours, routes, journey durations and fares remain blank unless sourced.
5. No fake visitor reviews are generated. A review template is provided for future consented or sourced reviews.
6. Destination image manifest rows are created for all 1,000 destinations, but image files are not fabricated. Add genuine images with source URL, photographer, license, and attribution.
7. FAQ entries are generated from existing destination CSV fields. They are dataset-derived information, not independent verification or visitor reviews.

## Generated files

Run the builder to create:

| File | Purpose |
|---|---|
| `data/supporting/hotels.csv` | Real directory-listed hotel leads plus clearly marked illustrative placeholders |
| `data/supporting/restaurants.csv` | Real directory-listed restaurant leads plus clearly marked illustrative placeholders |
| `data/supporting/transportation.csv` | Existing transport context linked to each destination; route facts intentionally blank |
| `data/supporting/destination_images.csv` | One image-manifest row for each destination |
| `data/supporting/reviews_faq_knowledge_base.csv` | Five destination FAQ entries per destination |
| `data/supporting/visitor_reviews_template.csv` | Empty schema for genuine reviews; no fabricated review content |
| `data/supporting/destination_image_candidates.csv` | Wikimedia Commons search candidates awaiting manual relevance and license review |

## Build supporting datasets

From the repository root:

```bash
python scripts/build_supporting_datasets.py
```

The script is idempotent: rerunning it rebuilds the CSV files from the current destination catalogue and the curated seed list. It also resets the image manifest to its initial missing-image state, so do not rerun it after manually curating image-manifest rows unless you have backed up those edits.

## Destination image research workflow

The image manifest deliberately starts with blank image paths and source metadata. The project does not generate fake destination photographs or automatically use unreviewed search results.

Search Wikimedia Commons for the first 30 destinations:

```bash
python scripts/collect_destination_image_candidates.py
```

Search all 1,000 destinations (this makes many API requests):

```bash
python scripts/collect_destination_image_candidates.py --limit 0
```

Optional controls:

```bash
python scripts/collect_destination_image_candidates.py --limit 30 --candidates-per-destination 5 --delay 2
```

The collector waits 1.5 seconds between requests by default and retries temporary
HTTP 429/5xx responses with exponential backoff (up to four retries), respecting
a numeric `Retry-After` header when supplied. This reduces request bursts but
cannot guarantee that Wikimedia will not apply a temporary rate limit. If a
batch still receives 429 responses, stop and retry later with a longer delay
(for example, `--delay 3`).

Each run replaces `destination_image_candidates.csv`; copy or back up any
previous candidate file before running a new batch if you need to preserve it.

The script creates `data/supporting/destination_image_candidates.csv` containing Commons file page, image URL, license metadata, author/credit and description where available. It does **not** download, approve, or attach the images.

Before using a candidate:
1. Open its Commons file page and confirm the image actually depicts the named destination (not merely a similarly named place).
2. Check the exact license and its reuse requirements on the file page. The script's license status is only a preliminary metadata filter, not legal approval.
3. Record the required author/photographer credit and attribution.
4. Only after manual review, copy the approved image URL, source URL, author, license and attribution into the matching row in `destination_images.csv`; set `image_status` to `collected` and `verification_status` to `manually_reviewed`.
5. Download/store an image locally only when the license permits it, and record the relative `image_path`. Keep the original source page for attribution.

Do not use an image with unclear rights, missing source metadata, or uncertain destination relevance. A Commons search result is a candidate, not a verified destination photo. Start with a small reviewed set for the app demo rather than attempting to collect 1,000 images at once.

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

- `directory_listed_real_business`: A named business found in a directory/source; current operation not confirmed.
- `illustrative_placeholder`: Synthetic demonstration row; not a real-world business.
- `dataset_derived_not_independently_verified`: FAQ generated from existing destination CSV fields.
- `missing_needs_real_image`: Image has not yet been collected.
- `needs_manual_relevance_review`: Image search candidate not yet approved for the destination.
- `unverified_no_route_or_fare_claim`: Existing free-text transport context only; no route or fare claim.

## Important limitations

The supporting catalogue intentionally combines a small number of directory-listed leads with one synthetic demo profile per destination. Synthetic names and profile features provide enough variety to demonstrate preprocessing, feature encoding, model training, scoring and recommendation ranking for the academic project. They are not real-world listings. Keep real and synthetic records distinguishable through `record_type`, `verification_status` and `notes`; show a clear Demo/Synthetic label in the app and presentation. Real directory leads are associated at town/area level and are not verified attraction-level proximity. Do not claim real distance or live availability because business coordinates and verified route data are not supplied.

## Streamlit integration — hotel and restaurant recommendations

The AI Itinerary Planner now includes **Stay & Dine Near Your Trip** after the itinerary section. It uses the selected destination's `town_or_area` and `state_region` to retrieve supporting records and ranks them with the existing TF-IDF/cosine-similarity models.

- Hotel preferences can include price tier and facilities such as breakfast, Wi-Fi or a garden.
- Restaurant preferences can include cuisine, local food, vegetarian options or café style.
- Directory-listed records are shown separately from synthetic demonstration profiles.
- Synthetic profiles are hidden in a collapsed section and explicitly labelled **not a real business**.
- Directory-listed records include their source directory link where one is available. A listing is not proof of current operation, availability, or current prices.
- Area matching is at town/locality level. It does not prove a business is beside a particular attraction.
- Recommendation similarity is a ranking score, not a probability, business rating, or quality guarantee.

The supporting model artifacts are loaded from `models/supporting_hotel_recommender.joblib` and `models/supporting_restaurant_recommender.joblib`. If these files are missing or the CSV catalogues have been rebuilt, retrain them from the repository root:

```bash
python ai_model/train_supporting_models.py
```

