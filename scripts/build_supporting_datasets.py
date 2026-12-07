#!/usr/bin/env python3
"""Build destination-linked supporting datasets.

Real businesses are included only as directory-listed leads with source URLs.
Generated fallback accommodation/food rows are explicitly illustrative and
must never be presented as real businesses. No prices, ratings, opening hours,
or operational status are invented.
"""
from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATIONS = ROOT / "data" / "myanmar_1000_tourist_destinations_enriched.csv"
OUT = ROOT / "data" / "supporting"

# Directory-listed business leads. Listing is not proof of current operation.
# Sources are stored per row; ratings, prices and live status are intentionally blank.
HOTEL_SEEDS = [
    ("H-REAL-001", "The Strand Hotel", "Yangon", "Yangon Region", "No. 92, Strand Road, Yangon", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-002", "Governor's Residence", "Yangon", "Yangon Region", "35 Taw Win Road, Dagon Township, Yangon", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-003", "Sule Shangri-La Hotel", "Yangon", "Yangon Region", "223 Sule Pagoda Road, Yangon", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-004", "Chatrium Hotel Royal Lake Yangon", "Yangon", "Yangon Region", "Natmauk Road, Tamwe Township, Yangon", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-005", "Summit Parkview Hotel", "Yangon", "Yangon Region", "350 Ahlone Road, Yangon", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-006", "Aureum Palace Hotel & Resort", "Bagan", "Mandalay Region", "Near Bagan Viewing Tower, Min Nan Thu Village, Nyaung-U", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-007", "Thiripyitsaya Sakura Hotel", "Bagan", "Mandalay Region", "Old Bagan Archaeological Zone", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-008", "The Hotel @ Tharabar Gate", "Bagan", "Mandalay Region", "Adjacent to Tharabar Gate, Old Bagan", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-009", "Thazin Garden Hotel", "Bagan", "Mandalay Region", "Thazin Road, New Bagan", "https://naviplustravelmyanmar.com/hotels-in-myanmar/", "Navi Plus Travels hotel directory"),
    ("H-REAL-010", "Sedona Hotel Mandalay", "Mandalay", "Mandalay Region", "26th and 66th Street, Mandalay", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-011", "Mandalay City Hotel", "Mandalay", "Mandalay Region", "26th Street, between 82nd and 83rd Street, Mandalay", "https://myanmartravelinformation.com/free-tour-info/hotels.html", "Myanmar Travel Information hotel directory"),
    ("H-REAL-012", "Inle Princess Resort", "Inle Lake", "Shan State", "Magyizin Village, Inle Lake", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-013", "Inle Lake View Resort & Spa", "Inle Lake", "Shan State", "Kaung Daing Village, Inle Lake", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-014", "Paradise Inle Resort", "Inle Lake", "Shan State", "Maing Thauk Village, Inle Lake", "https://anjmyanmar.com/hotel-information/", "ANJ Travel & Tour hotel directory"),
    ("H-REAL-015", "Amata Resort & Spa", "Ngapali", "Rakhine State", "Ngapali Beach, Thandwe", "https://www.mm-hotels.com/en/all-hotels/", "Myanmar Accommodations directory"),
    ("H-REAL-016", "Bayview - The Beach Resort", "Ngapali", "Rakhine State", "Ngapali Beach, Thandwe", "https://www.mm-hotels.com/en/all-hotels/", "Myanmar Accommodations directory"),
    ("H-REAL-017", "Hilton Nay Pyi Taw", "Naypyidaw", "Naypyidaw Union Territory", "Nay Pyi Taw", "https://www.mm-hotels.com/en/all-hotels/", "Myanmar Accommodations directory"),
    ("H-REAL-018", "Parkroyal Nay Pyi Taw", "Naypyidaw", "Naypyidaw Union Territory", "Jade Villa, Nay Pyi Taw", "https://www.mm-hotels.com/en/", "Myanmar Accommodations directory"),
]
RESTAURANT_SEEDS = [
    ("R-REAL-001", "Rangoon Tea House", "Yangon", "Yangon Region", "Myanmar cuisine / tea house", "https://www.quartzmountain.org/places/restaurants?destination=myanmar", "Myanmar restaurant directory"),
    ("R-REAL-002", "Feel Myanmar Food", "Yangon", "Yangon Region", "Myanmar cuisine", "https://www.quartzmountain.org/places/restaurants?destination=myanmar", "Myanmar restaurant directory"),
    ("R-REAL-003", "999 Shan Noodle Shop", "Yangon", "Yangon Region", "Shan noodles", "https://www.quartzmountain.org/places/restaurants?destination=myanmar", "Myanmar restaurant directory"),
    ("R-REAL-004", "MinGaLaBar Myanmar Restaurant", "Mandalay", "Mandalay Region", "Myanmar traditional cuisine", "https://www.mingalabarrestaurant.com/our-branches/", "Official restaurant branches page"),
    ("R-REAL-005", "Aye Myit Tar Myanmar Restaurant", "Mandalay", "Mandalay Region", "Myanmar cuisine", "https://www.quartzmountain.org/places/restaurants?destination=myanmar", "Myanmar restaurant directory"),
    ("R-REAL-006", "Sanon Restaurant", "Bagan", "Mandalay Region", "Myanmar / Asian cuisine", "https://www.travelfish.org/eatandmeet/burma_myanmar/central_burma_myanmar/mandalay_region/bagan/eat", "Travelfish Bagan restaurant guide"),
    ("R-REAL-007", "Star Beam Bistro", "Bagan", "Mandalay Region", "Myanmar / Asian cuisine", "https://www.travelfish.org/eatandmeet/burma_myanmar/central_burma_myanmar/mandalay_region/bagan/eat", "Travelfish Bagan restaurant guide"),
    ("R-REAL-008", "Weather Spoon's Bagan", "Bagan", "Mandalay Region", "Myanmar / Western cuisine", "https://www.travelfish.org/eatandmeet/burma_myanmar/central_burma_myanmar/mandalay_region/bagan/eat", "Travelfish Bagan restaurant guide"),
    ("R-REAL-009", "Green Elephant Restaurant", "Bagan", "Mandalay Region", "Myanmar cuisine", "https://www.travelfish.org/eatandmeet/burma_myanmar/central_burma_myanmar/mandalay_region/bagan/eat", "Travelfish Bagan restaurant guide"),
    ("R-REAL-010", "MinGaLaBar Myanmar Restaurant - Nay Pyi Taw", "Naypyidaw", "Naypyidaw Union Territory", "Myanmar traditional cuisine", "https://www.mingalabarrestaurant.com/our-branches/", "Official restaurant branches page"),
]

def read_destinations():
    with DESTINATIONS.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"No destination records found in {DESTINATIONS}")
    ids = [r.get("destination_id", "").strip() for r in rows]
    if any(not x for x in ids) or len(ids) != len(set(ids)):
        raise ValueError("Destination IDs must be present and unique.")
    return rows

def write_csv(path: Path, fields: list[str], rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)

def matching_area_destinations(seed_area: str, destinations: list[dict]) -> list[dict]:
    """Return all catalogue destinations associated with a seed's broad town/area.

    This is an area-level text association, not a verified proximity calculation.
    It deliberately does not select one attraction as the business's exact location.
    """
    aliases = {
        "yangon": ("yangon",),
        "bagan": ("bagan", "nyaung-u", "nyaung u", "old bagan", "new bagan"),
        "mandalay": ("mandalay",),
        "inle lake": ("inle", "nyaung shwe", "nyaungshwe", "maing thauk", "kaung daing"),
        "ngapali": ("ngapali", "thandwe"),
        "naypyidaw": ("naypyidaw", "nay pyi taw", "ottarathiri", "zabuthiri", "dekkhina", "dek khina"),
    }
    terms = aliases.get(seed_area.casefold(), (seed_area.casefold(),))
    matches = []
    for destination in destinations:
        area = (destination.get("town_or_area") or "").casefold()
        name = (destination.get("destination_name") or "").casefold()
        if any(term in area or term in name for term in terms):
            matches.append(destination)
    return matches

def build():
    destinations = read_destinations()
    hotels, restaurants, transport, images, faq = [], [], [], [], []

    for seed in HOTEL_SEEDS:
        sid, name, area, region, address, url, source = seed
        matches = matching_area_destinations(area, destinations)
        if matches:
            hotels.append({
                "hotel_id": sid, "hotel_name": name, "destination_id": "",
                "destination_name": "", "area_match_destination_ids": ";".join(d["destination_id"] for d in matches),
                "area_match_destination_names": ";".join(d["destination_name"] for d in matches),
                "area_match_destination_count": len(matches), "association_scope": "township_or_area_only_not_verified_proximity",
                "state_region": region, "town_or_area": area, "address_or_area": address,
                "price_range": "", "facilities": "", "rating": "", "review_count": "",
                "latitude": "", "longitude": "", "source_url": url, "source_note": source,
                "record_type": "directory_listed_real_business", "verification_status": "listed_not_live_verified",
                "last_checked": "2026-12-07", "notes": "Directory listing only; confirm current operation, address, availability and prices before user-facing claims."
            })

    for seed in RESTAURANT_SEEDS:
        sid, name, area, region, food, url, source = seed
        matches = matching_area_destinations(area, destinations)
        if matches:
            restaurants.append({
                "restaurant_id": sid, "restaurant_name": name, "destination_id": "",
                "destination_name": "", "area_match_destination_ids": ";".join(d["destination_id"] for d in matches),
                "area_match_destination_names": ";".join(d["destination_name"] for d in matches),
                "area_match_destination_count": len(matches), "association_scope": "township_or_area_only_not_verified_proximity",
                "state_region": region, "town_or_area": area, "cuisine_or_food_type": food,
                "price_range": "", "rating": "", "review_count": "", "address_or_area": "",
                "latitude": "", "longitude": "", "source_url": url, "source_note": source,
                "record_type": "directory_listed_real_business", "verification_status": "listed_not_live_verified",
                "last_checked": "2026-12-07", "notes": "Directory listing only; confirm current operation, exact branch, address and prices before user-facing claims."
            })

    # One explicitly illustrative fallback per destination with no real business lead.
    linked_hotel_ids = {r["destination_id"] for r in hotels}
    linked_restaurant_ids = {r["destination_id"] for r in restaurants}
    hotel_name_patterns = ["Heritage Inn", "Riverside Lodge", "Sunrise Boutique Hotel", "Garden View Resort", "Hilltop Guesthouse", "Golden Lotus Stay", "Lake View Retreat", "Royal Orchid Hotel"]
    restaurant_name_patterns = ["Golden Bowl Kitchen", "Local Flavour House", "River View Cafe", "Heritage Food Garden", "Shan Taste Kitchen", "Pagoda View Restaurant", "Garden Dining House", "Sunset Food Corner"]
    hotel_price_bands = ["MMK 30,000-55,000/night", "MMK 55,000-90,000/night", "MMK 90,000-140,000/night", "MMK 140,000-220,000/night"]
    restaurant_price_bands = ["MMK 3,000-8,000/person", "MMK 5,000-12,000/person", "MMK 8,000-18,000/person", "MMK 12,000-25,000/person"]
    cuisine_profiles = ["Myanmar traditional cuisine", "Shan-inspired local cuisine", "Asian and local dishes", "Regional snacks and tea", "Vegetarian-friendly local dishes"]

    for demo_index, d in enumerate(destinations, start=1):
        did = d["destination_id"]
        region, town, name = d.get("state_region", ""), d.get("town_or_area", ""), d.get("destination_name", "")
        if did not in linked_hotel_ids:
            hotels.append({
                "hotel_id": f"H-DEMO-{did}", "hotel_name": f"{town or name} {hotel_name_patterns[(demo_index - 1) % len(hotel_name_patterns)]} Demo {demo_index:04d}",
                "destination_id": did, "destination_name": name, "area_match_destination_ids": did,
                "area_match_destination_names": name, "area_match_destination_count": 1,
                "association_scope": "illustrative_destination_link", "state_region": region, "town_or_area": town,
                "address_or_area": town, "price_range": hotel_price_bands[(demo_index - 1) % len(hotel_price_bands)] + " (synthetic)", "facilities": "Wi-Fi; breakfast option; air conditioning (synthetic demo profile)", "rating": f"{3.5 + ((demo_index * 7) % 15) / 10:.1f} (synthetic)",
                "review_count": "", "latitude": "", "longitude": "", "source_url": "", "source_note": "",
                "record_type": "illustrative_placeholder", "verification_status": "demo_only_not_a_real_business",
                "last_checked": "", "notes": "Synthetic named hotel profile and attributes generated for model training/demo only; not a real business. Name, price band, facilities and rating are fictional."
            })
        if did not in linked_restaurant_ids:
            restaurants.append({
                "restaurant_id": f"R-DEMO-{did}", "restaurant_name": f"{town or name} {restaurant_name_patterns[(demo_index - 1) % len(restaurant_name_patterns)]} Demo {demo_index:04d}",
                "destination_id": did, "destination_name": name, "area_match_destination_ids": did,
                "area_match_destination_names": name, "area_match_destination_count": 1,
                "association_scope": "illustrative_destination_link", "state_region": region, "town_or_area": town,
                "cuisine_or_food_type": cuisine_profiles[(demo_index - 1) % len(cuisine_profiles)] + " (synthetic)", "price_range": restaurant_price_bands[(demo_index - 1) % len(restaurant_price_bands)] + " (synthetic)",
                "rating": f"{3.4 + ((demo_index * 9) % 16) / 10:.1f} (synthetic)", "review_count": "", "address_or_area": town, "latitude": "", "longitude": "",
                "source_url": "", "source_note": "", "record_type": "illustrative_placeholder",
                "verification_status": "demo_only_not_a_real_business", "last_checked": "",
                "notes": "Synthetic named restaurant profile and attributes generated for model training/demo only; not a real business. Name, cuisine, price band and rating are fictional."
            })

        transport.append({
            "transport_id": f"T-{did}", "destination_id": did, "destination_name": name,
            "state_region": region, "town_or_area": town,
            "transport_options_from_destination_dataset": d.get("transport_options", ""),
            "transport_mode": "needs_route_verification", "origin_area": town,
            "estimated_distance_km": "", "estimated_duration_minutes": "", "estimated_cost_mmk": "",
            "schedule": "", "source_url": "", "record_type": "destination_dataset_context",
            "verification_status": "unverified_no_route_or_fare_claim",
            "notes": "Carries the existing destination CSV transport text only. No route, timetable, duration or fare is inferred."
        })

        base = [
            ("overview", f"What is {name}?", d.get("description", "")),
            ("location", f"Where is {name} located?", f"{name} is listed in {town}, {region}."),
            ("category", f"What type of destination is {name}?", f"It is categorized as {d.get('category', '')} / {d.get('attraction_type', '')}."),
            ("visit_planning", f"How long should I plan to visit {name}?", f"The dataset suggests {d.get('recommended_duration', '')}; this is an indicative planning estimate."),
            ("season", f"When is a suggested season to visit {name}?", f"The dataset lists {d.get('best_season', '')}; check current local conditions before travelling."),
        ]
        for idx, (kind, question, answer) in enumerate(base, start=1):
            faq.append({
                "knowledge_id": f"FAQ-{did}-{idx:02d}", "destination_id": did,
                "destination_name": name, "knowledge_type": "destination_faq",
                "topic": kind, "question": question, "answer": answer,
                "language": "en", "source_type": "destination_dataset_derived",
                "source_reference": "data/myanmar_1000_tourist_destinations_enriched.csv",
                "verification_status": "dataset_derived_not_independently_verified",
                "notes": "Generated from existing destination fields; not a visitor review or live operational fact."
            })

        images.append({
            "destination_id": did, "destination_name": name, "state_region": region,
            "town_or_area": town, "image_path": "", "source_url": "", "photographer": "",
            "license": "", "attribution": "", "is_primary": "1",
            "image_status": "missing_needs_real_image", "verification_status": "not_collected",
            "notes": "Add a genuine image with a source URL and compatible license. Do not use an unrelated image."
        })

    write_csv(OUT / "hotels.csv", [
        "hotel_id","hotel_name","destination_id","destination_name","area_match_destination_ids",
        "area_match_destination_names","area_match_destination_count","association_scope",
        "state_region","town_or_area","address_or_area","price_range","facilities","rating","review_count","latitude","longitude",
        "source_url","source_note","record_type","verification_status","last_checked","notes"
    ], hotels)
    write_csv(OUT / "restaurants.csv", [
        "restaurant_id","restaurant_name","destination_id","destination_name","area_match_destination_ids",
        "area_match_destination_names","area_match_destination_count","association_scope",
        "state_region","town_or_area","cuisine_or_food_type","price_range","rating","review_count","address_or_area","latitude","longitude",
        "source_url","source_note","record_type","verification_status","last_checked","notes"
    ], restaurants)
    write_csv(OUT / "transportation.csv", [
        "transport_id","destination_id","destination_name","state_region","town_or_area",
        "transport_options_from_destination_dataset","transport_mode","origin_area",
        "estimated_distance_km","estimated_duration_minutes","estimated_cost_mmk","schedule",
        "source_url","record_type","verification_status","notes"
    ], transport)
    write_csv(OUT / "destination_images.csv", [
        "destination_id","destination_name","state_region","town_or_area","image_path","source_url",
        "photographer","license","attribution","is_primary","image_status","verification_status","notes"
    ], images)
    write_csv(OUT / "reviews_faq_knowledge_base.csv", [
        "knowledge_id","destination_id","destination_name","knowledge_type","topic","question","answer",
        "language","source_type","source_reference","verification_status","notes"
    ], faq)
    write_csv(OUT / "visitor_reviews_template.csv", [
        "review_id","destination_id","reviewer_id_or_alias","rating","review_text","visit_date",
        "source_url_or_consent","language","record_type","verification_status"
    ], [])

    print("SUPPORTING DATASETS GENERATED")
    print(f"Destinations: {len(destinations)}")
    print(f"Hotels: {len(hotels)} (real directory-listed leads: {sum(x['record_type']=='directory_listed_real_business' for x in hotels)}; illustrative placeholders: {sum(x['record_type']=='illustrative_placeholder' for x in hotels)})")
    print(f"Restaurants: {len(restaurants)} (real directory-listed leads: {sum(x['record_type']=='directory_listed_real_business' for x in restaurants)}; illustrative placeholders: {sum(x['record_type']=='illustrative_placeholder' for x in restaurants)})")
    print(f"Transportation context rows: {len(transport)}")
    print(f"Destination image manifest rows: {len(images)}")
    print(f"FAQ knowledge rows: {len(faq)}")
    print("Visitor review rows: 0 (template only; no fake visitor reviews generated)")
    print(f"Output directory: {OUT}")

if __name__ == "__main__":
    build()
