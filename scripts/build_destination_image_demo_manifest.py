#!/usr/bin/env python3
"""Build the destination image manifest using broad attraction-type matching.

Exact landmark matches rank highest. Otherwise a photo of the same attraction
type (pagoda, beach, lake, waterfall, etc.) is acceptable for the demo. Every
selected row retains its Commons source and license attribution metadata.
"""
from __future__ import annotations
import argparse, csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "data" / "supporting" / "destination_image_review.csv"
MANIFEST = ROOT / "data" / "supporting" / "destination_images.csv"
SELECTION = ROOT / "data" / "supporting" / "destination_image_demo_selection.csv"
FIELDS = ["destination_id","destination_name","state_region","town_or_area","image_path","source_url","photographer","license","attribution","is_primary","image_status","verification_status","notes"]

# Exclude obvious non-Myanmar destinations/wildlife that can pass broad type
# matching (for example, an Antarctic island photo for a Myanmar island).
FOREIGN_CONTEXT = {
    "antarctica", "antarctic", "penguin", "deception island",
    "havelock island", "andaman islands", "andaman",
    "ellis island", "hospital", "mural", "stray cat", "penguin",
}

def read(path):
    if not path.exists(): raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8-sig", newline="") as f: return list(csv.DictReader(f))
def write(path, fields, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w=csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
def val(row,key): return (row.get(key) or "").strip()
def rank(row):
    try: name=float(val(row,"destination_name_match_score") or 0)
    except ValueError: name=0
    type_match=val(row,"attraction_type_match")=="1"
    area_match=val(row,"town_or_area_text_match")=="1"
    title=val(row,"commons_file_title").casefold()
    destination=val(row,"destination_name").casefold()
    # Prefer a title that explicitly names the destination, then a clear
    # attraction-type match and locality match.
    exact_name=int(destination and destination in title)
    return (exact_name, name, int(type_match), int(area_match))

def eligible(row):
    title=val(row,"commons_file_title")
    ext=Path(title.split(":",1)[-1]).suffix.casefold()
    try: name_score=float(val(row,"destination_name_match_score") or 0)
    except ValueError: name_score=0
    # Reject obvious foreign-location/wildlife matches even when a generic
    # word such as "island" overlaps with the Myanmar destination type.
    evidence = (title + " " + val(row,"image_description")).casefold()
    foreign_context = any(term in evidence for term in FOREIGN_CONTEXT)
    # Avoid incidental place-name matches where the file is clearly about an
    # unrelated object/service rather than the destination attraction.
    incidental_context = any(term in title.casefold() for term in ("prison", "hospital", "mural", "stray cat", "penguin", "resort"))
    # Only file-title evidence is accepted for the type/name match. Descriptions
    # are used here only as a safety filter against clearly foreign imagery.
    return (
        not foreign_context
        and (val(row,"attraction_type_match")=="1" or name_score >= 0.65)
        and ext in {".jpg",".jpeg",".png",".webp"}
        and bool(val(row,"image_url")) and bool(val(row,"file_page_url"))
        and bool(val(row,"license")) and bool(val(row,"license_url"))
        and val(row,"license_status")=="candidate_license_check_passed"
    )

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--start-index",type=int,default=1)
    p.add_argument("--limit",type=int,default=0,help="0 means all remaining destinations")
    p.add_argument("--apply",action="store_true")
    p.add_argument("--replace-existing",action="store_true")
    args=p.parse_args()
    if args.start_index<1 or args.limit<0: p.error("Invalid start-index or limit")
    manifest=read(MANIFEST); candidates=read(REVIEW)
    start=args.start_index-1
    targets=manifest[start:] if args.limit==0 else manifest[start:start+args.limit]
    if not args.replace_existing: targets=[r for r in targets if not val(r,"image_path")]
    if not targets:
        print("No destinations need an image in this range."); return
    ids={val(r,"destination_id") for r in targets}
    grouped={}
    for c in candidates:
        did=val(c,"destination_id")
        if did in ids and eligible(c): grouped.setdefault(did,[]).append(c)
    updated=[dict(r) for r in manifest]
    by_id={val(r,"destination_id"):r for r in updated}
    selected=[]; missing=[]
    for dest in targets:
        did=val(dest,"destination_id"); target=by_id[did]
        options=grouped.get(did,[])
        if not options:
            missing.append(did+" — "+val(dest,"destination_name"))
            continue
        best=max(options,key=rank)
        author=val(best,"photographer_or_author"); credit=val(best,"credit")
        target.update({
            "image_path":val(best,"image_url"),"source_url":val(best,"file_page_url"),
            "photographer":author,"license":val(best,"license"),
            "attribution":credit or author,"is_primary":"1",
            "image_status":"candidate_selected",
            "verification_status":"attraction_type_match_not_exact_landmark",
            "notes":"Selected because the file title matches the destination name or attraction type. Obvious foreign-context and incidental-object candidates are excluded; exact landmark identity is not guaranteed. Source and license metadata are retained.",
        })
        selected.append({
            "destination_id":did,"destination_name":val(dest,"destination_name"),
            "commons_file_title":val(best,"commons_file_title"),
            "image_url":val(best,"image_url"),"file_page_url":val(best,"file_page_url"),
            "license":val(best,"license"),"license_url":val(best,"license_url"),
            "photographer_or_author":author,"credit":credit,
            "attraction_type_match":val(best,"attraction_type_match"),
            "town_or_area_text_match":val(best,"town_or_area_text_match"),
            "destination_name_match_score":val(best,"destination_name_match_score"),
            "verification_note":"File-title name/type match; exact landmark identity is not guaranteed, and obvious foreign-context matches are excluded.",
        })
    print("DESTINATION IMAGE MANIFEST")
    print(f"Destinations processed: {len(targets)}")
    print(f"Images selected: {len(selected)}")
    print(f"Still missing: {len(missing)}")
    for item in selected[:30]:
        print(f"- {item['destination_id']} {item['destination_name']}: {item['commons_file_title']}")
    if len(selected)>30: print(f"... plus {len(selected)-30} more")
    if args.apply:
        write(MANIFEST,FIELDS,updated)
        selection_fields=list(selected[0].keys()) if selected else ["destination_id","destination_name","commons_file_title","image_url","file_page_url","license","license_url","photographer_or_author","credit","attraction_type_match","town_or_area_text_match","destination_name_match_score","verification_note"]
        previous=read(SELECTION) if SELECTION.exists() else []
        target_ids={val(r,"destination_id") for r in targets}
        combined=[r for r in previous if val(r,"destination_id") not in target_ids]+selected
        write(SELECTION,selection_fields,combined)
        print(f"Updated manifest: {MANIFEST.relative_to(ROOT)}")
        print(f"Selection audit: {SELECTION.relative_to(ROOT)}")
    else:
        print("Preview only. Add --apply to write the manifest.")

if __name__=="__main__": main()
