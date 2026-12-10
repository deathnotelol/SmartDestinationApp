#!/usr/bin/env python3
"""Replace synthetic SVG fallbacks with real, geotagged, openly licensed Commons photos.

Only actual raster photographs with a readable file page, creator and reuse license
are accepted. Searches are centred on catalogue coordinates; no generated artwork
or unrelated generic stock images are used as destination photos.
"""
from __future__ import annotations
import csv, json, re, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data/myanmar_1000_tourist_destinations_enriched.csv"
MANIFEST = ROOT / "data/supporting/destination_images.csv"
GENERATED = ROOT / "data/images/generated"
API = "https://commons.wikimedia.org/w/api.php"
UA = "SmartDestinationApp/1.0 (academic destination photo sourcing; contact via GitHub)"
FIELDS = ["destination_id","destination_name","state_region","town_or_area","image_path","source_url","photographer","license","attribution","is_primary","image_status","verification_status","notes"]
ALLOWED = {"cc0","cc-by","cc-by-sa","cc-by-2.0","cc-by-2.5","cc-by-3.0","cc-by-4.0","cc-by-sa-2.0","cc-by-sa-2.5","cc-by-sa-3.0","cc-by-sa-4.0","pd","public domain","publicdomain"}

def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f: return list(csv.DictReader(f))

def api(params):
    req=Request(API+"?"+urlencode(params),headers={"User-Agent":UA,"Accept":"application/json"})
    with urlopen(req,timeout=30) as r: return json.loads(r.read().decode("utf-8"))

def meta_value(ext, key):
    v=ext.get(key,{})
    return re.sub(r"<[^>]+>"," ",str(v.get("value",""))).strip()

def usable_license(ext):
    raw=meta_value(ext,"LicenseShortName")
    code=meta_value(ext,"License").lower()
    combined=(raw+" "+code).lower()
    return raw if any(x in combined for x in ("cc0","cc by","cc-by","public domain","pd")) else ""

def search_photo(dest):
    lat=(dest.get("latitude") or "").strip(); lon=(dest.get("longitude") or "").strip()
    try: latf=float(lat); lonf=float(lon)
    except (TypeError,ValueError): return None
    if not (-90<=latf<=90 and -180<=lonf<=180): return None
    try:
        data=api({"action":"query","list":"geosearch","gscoord":f"{latf}|{lonf}","gsradius":10000,"gsnamespace":6,"gsprimary":"all","gslimit":30,"format":"json"})
        hits=data.get("query",{}).get("geosearch",[])
        if not hits: return None
        titles="|".join(x["title"] for x in hits[:30])
        info=api({"action":"query","titles":titles,"prop":"imageinfo","iiprop":"url|extmetadata|mime|size","iiurlwidth":1280,"format":"json"})
        pages=info.get("query",{}).get("pages",{})
        by_title={p.get("title"):p for p in pages.values()}
        # Prefer the closest geotagged image that is an actual photo and has usable rights metadata.
        for hit in sorted(hits,key=lambda x:float(x.get("dist",999999))):
            page=by_title.get(hit["title"],{})
            ii=(page.get("imageinfo") or [{}])[0]
            mime=ii.get("mime","")
            if not mime.startswith("image/") or mime in ("image/svg+xml","image/gif"): continue
            ext=ii.get("extmetadata",{})
            license_name=usable_license(ext)
            author=meta_value(ext,"Artist") or meta_value(ext,"Credit")
            if not license_name or not author: continue
            desc=meta_value(ext,"ImageDescription")
            url=ii.get("thumburl") or ii.get("url")
            if not url: continue
            return {
                "image_path":url,"source_url":"https://commons.wikimedia.org/wiki/"+hit["title"].replace(" ","_"),
                "photographer":author,"license":license_name,
                "attribution":meta_value(ext,"Credit") or author,
                "notes":f"Real geotagged Wikimedia Commons image within {float(hit.get('dist',0)):.0f} metres of catalogue coordinate. Photo identity/content still requires visual confirmation. {desc[:400]}",
                "distance":float(hit.get("dist",0))
            }
    except (HTTPError,URLError,TimeoutError,ValueError,KeyError) as e:
        print(f"Commons lookup warning for {dest.get('destination_id')}: {e}")
    return None

def main():
    destinations=read(CATALOGUE); current=read(MANIFEST)
    old={r.get("destination_id",""):dict(r) for r in current}
    rows=[]; found=preserved=missing=0
    for i,d in enumerate(destinations,1):
        did=(d.get("destination_id") or "").strip()
        row=old.get(did,{})
        for k in ("destination_id","destination_name","state_region","town_or_area"): row[k]=(d.get(k) or "").strip()
        status=(row.get("image_status") or "").strip()
        # Preserve existing sourced photographs; discard only our synthetic SVG fallback.
        if status!="generated_illustration" and (row.get("image_path") or "").strip():
            preserved+=1; rows.append(row); continue
        photo=search_photo(d)
        if photo:
            row.update({"image_path":photo["image_path"],"source_url":photo["source_url"],"photographer":photo["photographer"],"license":photo["license"],"attribution":photo["attribution"],"is_primary":"1","image_status":"commons_geotagged_photo","verification_status":"geotagged_photo_needs_visual_review","notes":photo["notes"]})
            found+=1
        else:
            # Keep no synthetic image if no real photo can be sourced.
            row.update({"image_path":"","source_url":"","photographer":"","license":"","attribution":"","is_primary":"0","image_status":"missing_real_photo","verification_status":"no_geotagged_commons_photo_found","notes":"No suitable openly licensed geotagged Commons photograph found within 10 km. Do not replace with generated artwork or unrelated imagery."})
            missing+=1
        rows.append(row)
        if i%20==0: print(f"Progress {i}/{len(destinations)}; new real photos {found}; missing {missing}")
        time.sleep(0.15)
    MANIFEST.parent.mkdir(parents=True,exist_ok=True)
    with MANIFEST.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS,extrasaction="ignore");w.writeheader();w.writerows(rows)
    removed=0
    if GENERATED.exists():
        for p in GENERATED.glob("*.svg"):
            p.unlink();removed+=1
        try: GENERATED.rmdir()
        except OSError: pass
    print(json.dumps({"destinations":len(destinations),"existing_real_images_preserved":preserved,"new_geotagged_commons_photos":found,"without_real_photo":missing,"synthetic_svg_files_removed":removed},ensure_ascii=False,indent=2))

if __name__=="__main__": main()
