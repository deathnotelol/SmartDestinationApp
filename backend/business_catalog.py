"""SQLite-backed hotel and restaurant directory for the five pilot cities.

Seed records are sourced directory/official-site listings, not live availability checks.
Admin CRUD updates this catalogue without rebuilding recommendation model artifacts.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from src.database import DB_PATH, ensure_database

PILOT_CITIES = ("Yangon", "Mandalay", "Naypyidaw", "Bagan", "Taunggyi")

# type, name, city, region, address, details, source URL, website, phone
SEED_BUSINESSES = [
    ("hotel", "The Strand Hotel Yangon", "Yangon", "Yangon Region", "No. 92 Strand Road, Yangon", "Heritage hotel", "https://anjmyanmar.com/hotel-information/", "https://www.hotelthestrand.com/", "+95 1 824 3377"),
    ("hotel", "LOTTE HOTEL YANGON", "Yangon", "Yangon Region", "82 Sin Phyu Shin Avenue, Yangon", "Hotel beside Inya Lake", "https://www.lottehotel.com/yangon-hotel/en", "https://www.lottehotel.com/yangon-hotel/en", "+95 1 935 1000"),
    ("hotel", "Pan Pacific Yangon", "Yangon", "Yangon Region", "Corner of Bogyoke Aung San Road and Sule Pagoda Road, Yangon", "Hotel at Junction City", "https://www.panpacific.com/en/hotels-and-resorts/pp-yangon.html", "https://www.panpacific.com/en/hotels-and-resorts/pp-yangon.html", "+95 1 925 3810"),
    ("hotel", "Novotel Yangon Max", "Yangon", "Yangon Region", "459 Pyay Road, Yangon", "Hotel and conference facilities", "https://all.accor.com/", "https://all.accor.com/", "+95 1 230 5858"),
    ("hotel", "Meliá Yangon", "Yangon", "Yangon Region", "192 Kabar Aye Pagoda Road, Yangon", "Hotel beside Myanmar Plaza and Inya Lake", "https://www.melia.com/", "https://www.melia.com/", "+95 1 934 5000"),
    ("hotel", "Chatrium Hotel Royal Lake Yangon", "Yangon", "Yangon Region", "40 Natmauk Road, Tamwe Township, Yangon", "Hotel near Kandawgyi Lake", "https://www.chatrium.com/chatrium-hotel-royal-lake-yangon", "https://www.chatrium.com/chatrium-hotel-royal-lake-yangon", ""),
    ("hotel", "The Link 78 Mandalay Boutique Hotel", "Mandalay", "Mandalay Region", "No. 627, corner of 78th and 31st Street, Mandalay", "Boutique hotel", "https://www.edenhotelsandresorts.com/", "https://www.edenhotelsandresorts.com/", "+95 2 23120"),
    ("hotel", "The Link 83 Mandalay Boutique Hotel", "Mandalay", "Mandalay Region", "No. 597, 83rd Street, between 27th and 28th Street, Mandalay", "Boutique hotel", "https://www.edenhotelsandresorts.com/", "https://www.edenhotelsandresorts.com/", "+95 2 69035"),
    ("hotel", "Sedona Hotel Mandalay", "Mandalay", "Mandalay Region", "No. 1, Junction of 26th and 66th Street, Mandalay", "Hotel", "https://anjmyanmar.com/hotel-information/", "https://www.sedonahotels.com.sg/", ""),
    ("hotel", "Mandalay City Hotel", "Mandalay", "Mandalay Region", "26th Street, between 82nd and 83rd Street, Mandalay", "Hotel", "https://www.mandalaycityhotel.com/", "https://www.mandalaycityhotel.com/", ""),
    ("hotel", "Hotel Shwe Pyi Thar", "Mandalay", "Mandalay Region", "No. B-8, Pyin Oo Lwin Road, Mandalay", "Hotel", "https://today-myanmar.com/mandalay/", "https://www.hotelshwepyithar.com/", "+95 2 74402"),
    ("hotel", "Great Wall Hotel", "Mandalay", "Mandalay Region", "Block 901, Chanayetharzi North Quarter, Mandalay", "Hotel", "https://today-myanmar.com/mandalay/", "https://www.greatwall-hotel.com/", "+95 2 68460"),
    ("hotel", "Thingaha Hotel Nay Pyi Taw", "Naypyidaw", "Naypyidaw Union Territory", "3 Yaza Thingaha Road, Naypyidaw", "Hotel, restaurant and conference facilities", "https://www.edenhotelsandresorts.com/", "https://www.edenhotelsandresorts.com/", "+95 67 341 4123"),
    ("hotel", "PARKROYAL Nay Pyi Taw", "Naypyidaw", "Naypyidaw Union Territory", "Jade Villa, Naypyidaw", "Hotel", "https://www.parkroyalhotels.com/", "https://www.parkroyalhotels.com/", "+95 67 810 6088"),
    ("hotel", "The Lake Garden Hotel Nay Pyi Taw - MGallery", "Naypyidaw", "Naypyidaw Union Territory", "National Guest House, Dekkhina Thiri Road, Naypyidaw", "Hotel", "https://all.accor.com/", "https://all.accor.com/", "+95 9 44447 8374"),
    ("hotel", "Hilton Nay Pyi Taw", "Naypyidaw", "Naypyidaw Union Territory", "Jade Villa, Naypyidaw", "Hotel", "https://www.edenhotelsandresorts.com/", "https://www.hilton.com/", ""),
    ("hotel", "The Hotel @ Tharabar Gate", "Bagan", "Mandalay Region", "Near Tharabar Gate, Old Bagan, Nyaung-U", "Hotel with on-site dining", "https://tharabargate.com/", "https://tharabargate.com/", "+95 61 246 0037"),
    ("hotel", "Ananta Bagan", "Bagan", "Mandalay Region", "Wetgyi Inn, Nyaung-U, Bagan", "Boutique hotel", "https://anantabagan.com/", "https://anantabagan.com/", "+95 61 246 0384"),
    ("hotel", "Anavila Bagan", "Bagan", "Mandalay Region", "Bagan Hotel Zone 2, Shwe Twinn Village, Nyaung-U", "Hotel with clubhouse restaurant", "https://anavilabagan.com/", "https://anavilabagan.com/", "+95 9 257223798"),
    ("hotel", "Bagan Thande Hotel", "Bagan", "Mandalay Region", "Main Road, Old Bagan", "Riverside hotel", "https://www.baganthandehotel.com/", "https://www.baganthandehotel.com/", ""),
    ("hotel", "Aureum Palace Hotel & Resort Bagan", "Bagan", "Mandalay Region", "Near Bagan Viewing Tower, Min Nanthu Village, Nyaung-U", "Hotel and resort", "https://anjmyanmar.com/hotel-information/", "https://www.aureumpalacehotel.com/", ""),
    ("hotel", "Blue Bird Boutique Hotel Bagan", "Bagan", "Mandalay Region", "Myatlay Street, Bagan Myothit East, New Bagan", "Boutique hotel", "https://www.bluebirdhotelbagan.com/", "https://www.bluebirdhotelbagan.com/", ""),
    ("hotel", "Jasmine Taunggyi Hotel", "Taunggyi", "Shan State", "92 Bogyoke Aung San Road, Taunggyi", "Hotel with rooftop restaurant and cafe", "https://jasminetaunggyi.com/", "https://jasminetaunggyi.com/", "+95 9 883 347070"),
    ("hotel", "Taunggyi Hotel", "Taunggyi", "Shan State", "Shu Myaw Kynn Street, Forest Quarter, Taunggyi", "Heritage hotel", "https://www.tourismmyanmar.org/index.php/about-mtm/members-profiles/hotels/hotels-in-taunggyi-members/362-taunggyi-hotel", "https://www.taunggyihotel.com/", "+95 81 2121303"),
    ("hotel", "Mountain Star Hotel", "Taunggyi", "Shan State", "No. 64 E Circular Road, Taunggyi", "Hotel", "https://www.google.com/maps/search/?api=1&query=Mountain+Star+Hotel+Taunggyi", "", "+95 9 799 100099"),
    ("hotel", "Royal Taunggyi Hotel", "Taunggyi", "Shan State", "Taunggyi - Tarchileik Road, Taunggyi", "Hotel", "https://www.google.com/maps/search/?api=1&query=Royal+Taunggyi+Hotel", "", "+95 9 40309 7987"),
    ("hotel", "UCT Taunggyi Hotel", "Taunggyi", "Shan State", "No. 4 Bogyoke Aung San Road, Taunggyi", "Hotel", "https://www.google.com/maps/search/?api=1&query=UCT+Taunggyi+Hotel", "", "+95 9 782 346688"),

    ("restaurant", "Rangoon Tea House", "Yangon", "Yangon Region", "Ground Floor, 77-79 Pansodan Road, Yangon", "Myanmar cuisine and tea house", "https://www.rangoonteahouse.com/", "https://www.rangoonteahouse.com/", ""),
    ("restaurant", "Feel Myanmar Food", "Yangon", "Yangon Region", "No. 124 Pyidaungzu Yeiktha Street, Yangon", "Myanmar cuisine", "https://www.ycdc.gov.mm/frontend_about_yangon/7", "", "+95 9 730 48783"),
    ("restaurant", "999 Shan Noodle House", "Yangon", "Yangon Region", "130B, 34th Street, Yangon", "Shan noodles", "https://www.ycdc.gov.mm/frontend_about_yangon/7", "", "+95 1 389 363"),
    ("restaurant", "Min Lan Seafood", "Yangon", "Yangon Region", "No. 361 Shwe Gone Daing Road, Bahan Township, Yangon", "Seafood and Myanmar cuisine", "https://www.ycdc.gov.mm/frontend_about_yangon/7", "", "+95 9 253 042 456"),
    ("restaurant", "Fuji Coffee House", "Yangon", "Yangon Region", "Golden Valley, Yangon", "Coffee house and restaurant", "https://www.edenhotelsandresorts.com/", "https://www.edenhotelsandresorts.com/", ""),
    ("restaurant", "Signature Fine Dining & The Garden Bistro", "Yangon", "Yangon Region", "Kandawgyi Lake area, Yangon", "Fine dining and bistro", "https://www.edenhotelsandresorts.com/", "https://www.edenhotelsandresorts.com/", ""),
    ("restaurant", "MinGaLaBar Myanmar Restaurant - 71st Street", "Mandalay", "Mandalay Region", "71st Street, between 28th and 29th Street, Mandalay", "Myanmar traditional cuisine", "https://www.mingalabarrestaurant.com/our-branches/", "https://www.mingalabarrestaurant.com/", "+95 9 960011366"),
    ("restaurant", "Aye Myit Tar Myanmar Restaurant", "Mandalay", "Mandalay Region", "Mandalay", "Myanmar cuisine", "https://www.quartzmountain.org/places/restaurants?destination=myanmar", "", ""),
    ("restaurant", "MinGaLaBar Nay Pyi Taw Rest Camp East", "Naypyidaw", "Naypyidaw Union Territory", "201 Mile, Mandalay-Yangon Expressway East, Naypyidaw Rest Camp", "Myanmar traditional cuisine", "https://www.mingalabarrestaurant.com/our-branches/", "https://www.mingalabarrestaurant.com/", "+95 9 960011377"),
    ("restaurant", "MinGaLaBar Nay Pyi Taw Rest Camp West", "Naypyidaw", "Naypyidaw Union Territory", "201 Mile, Mandalay-Yangon Expressway West, Naypyidaw Rest Camp", "Myanmar traditional cuisine", "https://www.mingalabarrestaurant.com/our-branches/", "https://www.mingalabarrestaurant.com/", "+95 9 960011355"),
    ("restaurant", "Sanon Restaurant", "Bagan", "Mandalay Region", "Nyaung-U, Bagan", "Myanmar and Asian cuisine", "https://www.travelfish.org/eatandmeet/burma_myanmar/central_burma_myanmar/mandalay_region/bagan/eat", "", ""),
    ("restaurant", "Star Beam Bistro", "Bagan", "Mandalay Region", "Bagan", "Myanmar and Asian cuisine", "https://www.travelfish.org/eatandmeet/burma_myanmar/central_burma_myanmar/mandalay_region/bagan/eat", "", ""),
    ("restaurant", "Weather Spoon's Bagan", "Bagan", "Mandalay Region", "Bagan", "Myanmar and Western cuisine", "https://www.travelfish.org/eatandmeet/burma_myanmar/central_burma_myanmar/mandalay_region/bagan/eat", "", ""),
    ("restaurant", "Green Elephant Restaurant", "Bagan", "Mandalay Region", "Bagan", "Myanmar cuisine", "https://www.travelfish.org/eatandmeet/burma_myanmar/central_burma_myanmar/mandalay_region/bagan/eat", "", ""),
    ("restaurant", "Queen Saw Restaurant - Heritage Bagan Hotel", "Bagan", "Mandalay Region", "Heritage Bagan Hotel, Bagan", "Myanmar and international cuisine", "https://www.heritagebaganhotel.com.mm/dining.html", "https://www.heritagebaganhotel.com.mm/", ""),
    ("restaurant", "KMA Bagan Dining Room", "Bagan", "Mandalay Region", "KMA Bagan Hotel, Bagan", "Myanmar cuisine", "https://kmabaganhotel.com.mm/", "https://kmabaganhotel.com.mm/", ""),
    ("restaurant", "Anavila Bagan Clubhouse", "Bagan", "Mandalay Region", "Bagan Hotel Zone 2, Shwe Twinn Village, Nyaung-U", "Mediterranean and Burmese cuisine", "https://anavilabagan.com/index.php/en/facilities", "https://anavilabagan.com/", ""),
    ("restaurant", "Jasmine Restaurant", "Taunggyi", "Shan State", "6th Floor, Jasmine Taunggyi Hotel, 92 Bogyoke Aung San Road", "Shan and international cuisine", "https://jasminetaunggyi.com/dining", "https://jasminetaunggyi.com/", ""),
    ("restaurant", "Jasmine Café", "Taunggyi", "Shan State", "Ground Floor, Jasmine Taunggyi Hotel, Taunggyi", "Coffee and cafe", "https://jasminetaunggyi.com/dining", "https://jasminetaunggyi.com/", ""),
    ("restaurant", "The Peak Bar and Lounge - Taunggyi Hotel", "Taunggyi", "Shan State", "Taunggyi Hotel, Shu Myaw Kynn Street, Taunggyi", "Eurasian fusion cuisine and lounge", "https://www.tourismmyanmar.org/index.php/about-mtm/members-profiles/hotels/hotels-in-taunggyi-members/362-taunggyi-hotel", "https://www.taunggyihotel.com/", ""),
    ("restaurant", "UCT Taunggyi Hotel Restaurant", "Taunggyi", "Shan State", "UCT Taunggyi Hotel, No. 4 Bogyoke Aung San Road", "Hotel restaurant", "https://www.google.com/maps/search/?api=1&query=UCT+Taunggyi+Hotel+Restaurant", "", ""),
]

def _connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = str(db_path or DB_PATH)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    ensure_database(path)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn

def init_business_catalog(db_path: str | Path | None = None) -> None:
    with _connect(db_path) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS supporting_businesses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            business_type TEXT NOT NULL CHECK (business_type IN ('hotel','restaurant')),
            name TEXT NOT NULL,
            city TEXT NOT NULL,
            region TEXT NOT NULL DEFAULT '',
            address TEXT NOT NULL DEFAULT '',
            details TEXT NOT NULL DEFAULT '',
            price_range TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            website_url TEXT NOT NULL DEFAULT '',
            source_url TEXT NOT NULL DEFAULT '',
            image_url TEXT NOT NULL DEFAULT '',
            verification_status TEXT NOT NULL DEFAULT 'source_listed_not_live_verified',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(business_type, name, city)
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_supporting_city_type ON supporting_businesses(city,business_type,is_active)")
        count = conn.execute("SELECT COUNT(*) FROM supporting_businesses").fetchone()[0]
        if count == 0:
            conn.executemany("""INSERT OR IGNORE INTO supporting_businesses
                (business_type,name,city,region,address,details,source_url,website_url,phone,verification_status,is_active)
                VALUES(?,?,?,?,?,?,?,?,?,'source_listed_not_live_verified',1)""", SEED_BUSINESSES)
        conn.commit()

def _city_key(value: str) -> str:
    raw = (value or "").strip().casefold()
    aliases = {
        "yangon region": "yangon", "ရန်ကုန်": "yangon",
        "mandalay region": "mandalay", "မန္တလေး": "mandalay",
        "nay pyi taw": "naypyidaw", "naypyitaw": "naypyidaw", "naypyidaw union territory": "naypyidaw", "နေပြည်တော်": "naypyidaw",
        "nyaung-u": "bagan", "nyaung u": "bagan", "old bagan": "bagan", "new bagan": "bagan", "bagan (nyaung-u)": "bagan", "ပုဂံ": "bagan",
        "shan state": "taunggyi", "တောင်ကြီး": "taunggyi",
    }
    if raw in aliases:
        return aliases[raw]
    for city in PILOT_CITIES:
        if city.casefold() in raw:
            return city.casefold()
    return raw

def _public_record(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["id"] = str(item["id"])
    item["display_label"] = "Source listed · current operation not live-verified"
    item["record_type"] = "directory_listed_real_business"
    item["town_or_area"] = item.pop("city")
    item["state_region"] = item.pop("region")
    item["address_or_area"] = item.pop("address")
    item["features"] = item.pop("details")
    item["price_range"] = item.get("price_range") or ""
    return item

def list_businesses(*, business_type: str = "", city: str = "", search: str = "", db_path: str | Path | None = None) -> list[dict[str, Any]]:
    init_business_catalog(db_path)
    sql = "SELECT * FROM supporting_businesses WHERE 1=1"
    args: list[Any] = []
    if business_type in {"hotel","restaurant"}:
        sql += " AND business_type=?"; args.append(business_type)
    if city:
        sql += " AND lower(city)=?"; args.append(_city_key(city))
    if search:
        sql += " AND (lower(name) LIKE ? OR lower(address) LIKE ? OR lower(details) LIKE ?)"
        term = "%" + search.strip().casefold() + "%"
        args.extend([term,term,term])
    sql += " ORDER BY city,business_type,name"
    with _connect(db_path) as conn:
        return [dict(row) for row in conn.execute(sql,args).fetchall()]

def recommend_businesses(city: str, *, db_path: str | Path | None = None, top_k: int = 5) -> dict[str, list[dict[str, Any]]]:
    init_business_catalog(db_path)
    key = _city_key(city)
    if key not in {x.casefold() for x in PILOT_CITIES}:
        return {"hotels": [], "restaurants": []}
    with _connect(db_path) as conn:
        result: dict[str, list[dict[str, Any]]] = {}
        for kind in ("hotel","restaurant"):
            rows = conn.execute("""SELECT * FROM supporting_businesses
                WHERE is_active=1 AND lower(city)=? AND business_type=?
                ORDER BY CASE verification_status WHEN 'admin_verified' THEN 0 ELSE 1 END, name
                LIMIT ?""",(key,kind,top_k)).fetchall()
            result["hotels" if kind=="hotel" else "restaurants"] = [_public_record(row) for row in rows]
        return result

def save_business(payload: dict[str, Any], *, business_id: int | None = None, db_path: str | Path | None = None) -> dict[str, Any]:
    init_business_catalog(db_path)
    kind = str(payload.get("business_type","")).strip().lower()
    name = str(payload.get("name","")).strip()
    city = _city_key(str(payload.get("city","")))
    if kind not in {"hotel","restaurant"}:
        raise ValueError("Business type must be hotel or restaurant.")
    if not name or len(name)>160:
        raise ValueError("Business name is required and must be 160 characters or fewer.")
    source_url = str(payload.get("source_url","")).strip()
    if not source_url.startswith(("https://","http://")):
        raise ValueError("A valid http(s) source URL is required for every real business listing.")
    for url_field in ("website_url","image_url"):
        candidate = str(payload.get(url_field,"") or "").strip()
        if candidate and not candidate.startswith(("https://","http://")):
            raise ValueError(f"{url_field} must be a valid http(s) URL.")
    if city not in {x.casefold() for x in PILOT_CITIES}:
        raise ValueError("City must be one of the five pilot cities: Yangon, Mandalay, Naypyidaw, Bagan or Taunggyi.")
    region = str(payload.get("region","")).strip()
    if not region:
        region = {"yangon":"Yangon Region","mandalay":"Mandalay Region","naypyidaw":"Naypyidaw Union Territory","bagan":"Mandalay Region","taunggyi":"Shan State"}[city]
    fields = ["business_type","name","city","region","address","details","price_range","phone","website_url","source_url","image_url","verification_status","is_active"]
    values = [kind,name,city.title() if city!="naypyidaw" else "Naypyidaw",region]+[str(payload.get(k,"") or "").strip() for k in fields[4:12]]+[1 if payload.get("is_active",True) else 0]
    with _connect(db_path) as conn:
        try:
            if business_id is None:
                cur = conn.execute("INSERT INTO supporting_businesses ("+",".join(fields)+") VALUES ("+",".join("?" for _ in fields)+")",values)
                saved_id = cur.lastrowid
            else:
                cur = conn.execute("UPDATE supporting_businesses SET "+",".join(f"{k}=?" for k in fields)+",updated_at=CURRENT_TIMESTAMP WHERE id=?",values+[business_id])
                if not cur.rowcount:
                    raise LookupError("Business not found.")
                saved_id = business_id
            conn.commit()
        except sqlite3.IntegrityError as exc:
            raise ValueError("A business with this name and type already exists in the selected city.") from exc
        row = conn.execute("SELECT * FROM supporting_businesses WHERE id=?",(saved_id,)).fetchone()
        return dict(row)

def delete_business(business_id: int, *, db_path: str | Path | None = None) -> None:
    init_business_catalog(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM supporting_businesses WHERE id=?",(business_id,))
        conn.commit()
        if not cur.rowcount:
            raise LookupError("Business not found.")
