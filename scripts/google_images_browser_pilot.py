#!/usr/bin/env python3
"""Small Google Images browser-scraping pilot; no search API/key is used.

Downloads at most 20 real raster image candidates for destinations currently
marked missing_real_photo. Google Images' Creative Commons usage-rights filter
is applied, but each source license and exact landmark identity still require
human review before production use.
"""
from __future__ import annotations
import csv, hashlib, json, re, time
from pathlib import Path
from urllib.parse import quote_plus, urlparse
from urllib.request import Request, urlopen
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "data/myanmar_1000_tourist_destinations_enriched.csv"
MANIFEST = ROOT / "data/supporting/destination_images.csv"
IMAGE_ROOT = ROOT / "data/images"
REPORT = ROOT / "reports/google_images_pilot.json"
LIMIT = 20
FIELDS = ["destination_id","destination_name","state_region","town_or_area","image_path","source_url","photographer","license","attribution","is_primary","image_status","verification_status","notes"]
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"

def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def safe_name(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:70] or "destination"

def download(url, path):
    req = Request(url, headers={"User-Agent": UA, "Referer": "https://www.google.com/"})
    with urlopen(req, timeout=25) as response:
        data = response.read(12 * 1024 * 1024 + 1)
        ctype = response.headers.get("Content-Type", "").split(";")[0].lower()
    if len(data) > 12 * 1024 * 1024 or ctype not in ("image/jpeg","image/png","image/webp"):
        raise ValueError(f"unsupported image response: {ctype}, {len(data)} bytes")
    ext = {"image/jpeg":".jpg","image/png":".png","image/webp":".webp"}[ctype]
    path = path.with_suffix(ext)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path

def main():
    catalogue = read_csv(CATALOGUE)
    manifest = read_csv(MANIFEST)
    by_id = {r.get("destination_id",""): r for r in manifest}
    targets = []
    for d in catalogue:
        row = by_id.get(d.get("destination_id",""), {})
        status = (row.get("image_status") or "").strip()
        if status in ("missing_real_photo", "missing", "missing_needs_real_image") or not (row.get("image_path") or "").strip():
            targets.append((d,row))
        if len(targets) >= LIMIT: break

    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page(user_agent=UA, viewport={"width":1440,"height":1000})
        for index,(d,row) in enumerate(targets,1):
            did = d.get("destination_id","")
            name = d.get("destination_name","").strip()
            area = d.get("town_or_area","").strip()
            region = d.get("state_region","").strip()
            query = f"{name} {area} {region} Myanmar"
            url = "https://www.google.com/search?tbm=isch&tbs=sur%3Afmc&q=" + quote_plus(query)
            item = {"destination_id":did,"destination_name":name,"query":query,"status":"not_found"}
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(5000)
                item["page_title"] = (page.title() or "")[:160]
                item["final_url"] = page.url[:500]
                item["page_text"] = (page.locator("body").inner_text(timeout=10000) or "")[:500]
                # Google's image result thumbnails; skip inline placeholders and tiny icons.
                candidates = page.locator("img").evaluate_all("""imgs => imgs.map(img => ({
                    src: img.currentSrc || img.src || '',
                    alt: img.alt || '',
                    width: img.naturalWidth || 0,
                    height: img.naturalHeight || 0,
                    link: img.closest('a')?.href || ''
                }))""")
                item["image_elements_seen"] = len(candidates)
                item["image_elements_with_http_src"] = sum(1 for x in candidates if (x.get("src") or "").startswith("http"))
                chosen = None
                for c in candidates:
                    src = c["src"]
                    if not src.startswith("http") or c["width"] < 180 or c["height"] < 120:
                        continue
                    if "gstatic.com" in urlparse(src).netloc and ("encrypted-tbn" in src or "google" in src):
                        # Google's cached thumbnail is acceptable only for this pilot,
                        # and is explicitly identified as a search-result preview.
                        chosen = c
                        break
                    if c["width"] >= 500 and c["height"] >= 300:
                        chosen = c
                        break
                if chosen:
                    dest_dir = IMAGE_ROOT / did
                    target = dest_dir / (safe_name(name) + "_google_pilot")
                    saved = download(chosen["src"], target)
                    rel = saved.relative_to(ROOT).as_posix()
                    row.update({
                        "destination_id":did,"destination_name":name,"state_region":region,"town_or_area":area,
                        "image_path":rel,"source_url":chosen.get("link") or url,
                        "photographer":"","license":"Google Images Creative Commons filter; original license not independently verified",
                        "attribution":"Original creator/source attribution pending verification",
                        "is_primary":"0","image_status":"google_images_candidate",
                        "verification_status":"needs_visual_and_license_review",
                        "notes":"Pilot only. Browser-scraped Google Images result; may be a Google thumbnail. Confirm exact destination, original source, creator and license before public use."
                    })
                    item.update({"status":"downloaded_review_candidate","image_path":rel,"source_page":chosen.get("link") or url,"bytes":saved.stat().st_size,"dimensions":"Google result thumbnail dimensions"})
                else:
                    item["status"]="no_usable_result"
            except Exception as e:
                item.update({"status":"error","error":str(e)[:500]})
            results.append(item)
            print(json.dumps({"progress":f"{index}/{len(targets)}",**item},ensure_ascii=False))
            time.sleep(2)
        browser.close()

    # Preserve every existing row; update only the 20 selected destinations.
    output = [by_id.get(d.get("destination_id",""), {}) for d in catalogue]
    result_by_id = {x["destination_id"]:x for x in results if x.get("status")=="downloaded_review_candidate"}
    for row in output:
        did=row.get("destination_id","")
        if did in result_by_id:
            # Find the updated target row from the working map.
            d=next((x for x in targets if x[0].get("destination_id")==did),None)
            if d: row.update(d[1])
    MANIFEST.parent.mkdir(parents=True,exist_ok=True)
    with MANIFEST.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS,extrasaction="ignore"); w.writeheader(); w.writerows(output)
    REPORT.parent.mkdir(parents=True,exist_ok=True)
    summary={"pilot_limit":LIMIT,"destinations_tested":len(targets),"downloaded":sum(x["status"]=="downloaded_review_candidate" for x in results),"not_found":sum(x["status"]=="no_usable_result" for x in results),"errors":sum(x["status"]=="error" for x in results),"results":results}
    REPORT.write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    print("PILOT SUMMARY")
    print(json.dumps({k:v for k,v in summary.items() if k!="results"},ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
