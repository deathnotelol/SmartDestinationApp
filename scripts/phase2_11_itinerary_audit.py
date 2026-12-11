"""Phase 2.11 AI itinerary planner audit.

Exercises the real FastAPI app + SQLite catalogue and the itinerary engine with:
starting cities, durations, budgets, regions, categories, seasons, travel
interests, travellers, saved-destination preferences, and missing
coordinate/cost scenarios.

All destinations and coords come from the real catalogue
(data/myanmar_1000_tourist_destinations_enriched.csv). Cost fields are the
existing illustrative DB estimates. No test value is fabricated.

Outputs:
    reports/phase2_11_itinerary_audit.json   (check results + sample itineraries)
"""
from __future__ import annotations

import json
import secrets
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from backend.main import app
from src.itinerary import generate_itinerary, _interest_boost
from src.database import get_all_destinations

client = TestClient(app)
REPORT: list[dict[str, str]] = []
SAMPLES: dict[str, dict] = {}

DAILY_TIME_LIMIT = 10.0
DAILY_TRAVEL_LIMIT = 6.0
DAILY_DISTANCE_LIMIT = 250.0


def check(name: str, condition: bool, detail: str = "") -> bool:
    REPORT.append({"check": name, "status": "PASS" if condition else "FAIL", "detail": detail})
    print(f"[{'PASS' if condition else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(condition)


def itinerary(payload: dict, headers: dict | None = None) -> dict:
    r = client.post("/api/itinerary", json=payload, headers=headers or {})
    return r.json(), r.status_code


def register() -> dict:
    username = f"itinerary_{secrets.token_hex(4)}"
    r = client.post("/api/auth/register", json={"username": username, "password": "test-password-123"})
    assert r.status_code == 200, r.text
    return {"X-Admin-Token": r.json()["token"]}


def place_ids(plan: dict) -> list[str]:
    out: list[str] = []
    for items in plan.get("days", {}).values():
        for row in items:
            out.append(dest_id(row))
    return out


def dest_id(row: dict) -> str:
    """Resolve the app-wide destination id (source_destination_id first)."""
    for column in ("source_destination_id", "destination_id", "id"):
        value = row.get(column)
        if value is not None and str(value).strip() not in ("", "nan", "none", "None"):
            return str(value).strip()
    return ""


def plan_is_time_feasible(plan: dict) -> bool:
    for breakdown in plan.get("daily_breakdown", {}).values():
        if breakdown.get("total_time_hours", 0) > DAILY_TIME_LIMIT + 1e-6:
            return False
        if breakdown.get("travel_hours", 0) > DAILY_TRAVEL_LIMIT + 1e-6:
            return False
        if breakdown.get("route_distance_km", 0) > DAILY_DISTANCE_LIMIT + 1e-6:
            return False
    return True


def daily_cost_sums_match(plan: dict) -> bool:
    components = ("transport_mmk", "accommodation_mmk", "food_mmk",
                  "entrance_mmk", "local_transport_mmk", "other_mmk")
    total = 0
    for breakdown in plan.get("daily_breakdown", {}).values():
        if abs(sum(breakdown.get(k, 0) for k in components) - breakdown.get("total_mmk", 0)) > 1:
            return False
        total += breakdown.get("total_mmk", 0)
    return abs(total - plan.get("estimated_total_mmk", 0)) <= 1


Catalogue = pd.DataFrame(client.get("/api/destinations?limit=2000").json()["results"])

# --------------------------------------------------------------------------- #
# 1. Starting cities
# --------------------------------------------------------------------------- #
print("\n== 1. Starting cities ==")
city_plans: dict[str, dict] = {}
for origin in ("Yangon", "Mandalay", "Naypyidaw", "Taunggyi", "Mawlamyine", "Bagan"):
    plan, status = itinerary({"origin": origin, "days": 3, "places_per_day": 2, "max_total_budget_mmk": 0})
    city_plans[origin] = plan
    check(f"origin {origin}: feasible", status == 200 and plan.get("feasible") is True)
    check(f"origin {origin}: echoed origin", plan.get("origin") == origin)
    if plan.get("feasible"):
        check(f"origin {origin}: time-feasible", plan_is_time_feasible(plan))
        check(f"origin {origin}: daily costs consistent", daily_cost_sums_match(plan))

SAMPLES["origin_Yangon_3d"] = city_plans["Yangon"]
SAMPLES["origin_Bagan_3d"] = city_plans["Bagan"]

# --------------------------------------------------------------------------- #
# 2. Durations
# --------------------------------------------------------------------------- #
print("\n== 2. Durations ==")
for days in (1, 2, 3, 5, 7):
    plan, status = itinerary({"origin": "Yangon", "days": days, "places_per_day": 2, "max_total_budget_mmk": 0})
    if status != 200:
        check(f"days={days}: 200 response", False, f"status={status}")
        continue
    if plan.get("feasible"):
        check(f"days={days}: planned_days <= requested", (plan.get("planned_days") or 0) <= days)
        check(f"days={days}: places <= cap", plan.get("total_places", 0) <= days * 2)
    else:
        check(f"days={days}: infeasible handled cleanly", "days" in plan and plan["days"] == {})

# --------------------------------------------------------------------------- #
# 3. Budgets
# --------------------------------------------------------------------------- #
print("\n== 3. Budgets ==")
plan_uncapped, _ = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2, "max_total_budget_mmk": 0})
baseline_total = plan_uncapped.get("estimated_total_mmk", 0)
check("uncapped plan feasible", plan_uncapped.get("feasible") is True, f"total={baseline_total}")
if baseline_total:
    generous = int(baseline_total * 1.5)
    plan_ok, _ = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2, "max_total_budget_mmk": generous})
    check("generous budget respected", plan_ok.get("estimated_total_mmk", 0) <= generous)
    tight = int(baseline_total * 0.4)
    plan_tight, _ = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2, "max_total_budget_mmk": tight})
    if plan_tight.get("feasible"):
        check("tight budget respected", plan_tight.get("estimated_total_mmk", 0) <= tight,
              f"total={plan_tight.get('estimated_total_mmk')} cap={tight}")
    else:
        check("tight budget flagged as unavailable", plan_tight.get("budget_unavailable") is True
              or plan_tight.get("travel_feasibility_unavailable") is True)
    check("remaining budget reported", plan_ok.get("remaining_budget_mmk") == generous - plan_ok.get("estimated_total_mmk", 0))

# --------------------------------------------------------------------------- #
# 4. Regions
# --------------------------------------------------------------------------- #
print("\n== 4. Regions ==")
for region in ("Shan State", "Mandalay Region", "Yangon Region"):
    plan, status = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2, "region": region, "max_total_budget_mmk": 0})
    if status != 200:
        check(f"region {region}: 200 response", False)
        continue
    if plan.get("feasible"):
        rows = [row for items in plan["days"].values() for row in items]
        ok = all(str(row.get("state_region") or row.get("region") or "").casefold() == region.casefold() for row in rows)
        check(f"region {region}: only in-region destinations", ok, f"{len(rows)} places")
    else:
        check(f"region {region}: region handled", plan.get("days") == {})

# --------------------------------------------------------------------------- #
# 5. Categories
# --------------------------------------------------------------------------- #
print("\n== 5. Categories ==")
plan_cat, status = itinerary({"origin": "Mandalay", "days": 3, "places_per_day": 2,
                              "category": "Religious", "region": "Mandalay Region", "max_total_budget_mmk": 0})
if status == 200 and plan_cat.get("feasible"):
    rows = [row for items in plan_cat["days"].values() for row in items]
    check("category Religious: only Religious", all(str(row.get("category")) == "Religious" for row in rows))
else:
    check("category Religious: handled", status == 200)

# --------------------------------------------------------------------------- #
# 6. Travel interests
# --------------------------------------------------------------------------- #
print("\n== 6. Travel interests ==")
plan_int, status = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2,
                              "interests": ["beach", "temple"], "max_total_budget_mmk": 0})
check("interests echoed", status == 200 and plan_int.get("interests") == ["beach", "temple"])
check("interest boost scores matching tags",
      _interest_boost(pd.Series({"activity_tags": "Swimming, beach walks", "category": "Beach"}), ["beach"]) == 1.0)
check("interest boost ignores non-matches",
      _interest_boost(pd.Series({"activity_tags": "Shopping"}), ["beach"]) == 0.0)

# --------------------------------------------------------------------------- #
# 7. Travellers scaling
# --------------------------------------------------------------------------- #
print("\n== 7. Travellers ==")
one, _ = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2, "travelers": 1, "max_total_budget_mmk": 0})
two, _ = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2, "travelers": 2, "max_total_budget_mmk": 0})
same_places = place_ids(one) == place_ids(two)
check("travellers do not change the route", same_places)
if one.get("feasible") and two.get("feasible"):
    cb1, cb2 = one["cost_breakdown"], two["cost_breakdown"]
    check("transport unchanged by travellers", cb2.get("transport_mmk") == cb1.get("transport_mmk"))
    check("food scales with travellers", cb2.get("food_mmk") == cb1.get("food_mmk") * 2,
          f"{cb1.get('food_mmk')} -> {cb2.get('food_mmk')}")
    check("entrance scales with travellers", cb2.get("entrance_mmk") == cb1.get("entrance_mmk") * 2)
    check("rooms twin-shared (2 travellers = 1 room)", two.get("rooms") == 1)
    check("total grows with travellers", two.get("estimated_total_mmk", 0) > one.get("estimated_total_mmk", 0))

# --------------------------------------------------------------------------- #
# 8. Straight-line vs road distance + overnight
# --------------------------------------------------------------------------- #
print("\n== 8. Distance distinction & overnight ==")
multi_day = city_plans["Yangon"] if city_plans["Yangon"].get("feasible") else None
if multi_day:
    days_sorted = sorted(multi_day["daily_breakdown"].keys(), key=lambda k: int(k.split()[1]))
    straight_ok = True
    for day in days_sorted:
        bd = multi_day["daily_breakdown"][day]
        if bd.get("route_distance_km", 0) + 1e-6 < bd.get("straight_line_distance_km", 0):
            straight_ok = False
    check("road distance >= straight-line distance each day", straight_ok)
    check("per-day straight-line field present",
          all("straight_line_distance_km" in multi_day["daily_breakdown"][d] for d in days_sorted))
    overnight_ok = all(multi_day["daily_breakdown"][d].get("overnight_stop") for d in days_sorted[:-1])
    last_none = multi_day["daily_breakdown"][days_sorted[-1]].get("overnight_stop") is None
    check("overnight stops set on all but the last day", overnight_ok and last_none)
    first_place = multi_day["days"][days_sorted[0]][0]
    check("per-leg straight-line/road fields present",
          "estimated_leg_straight_line_km" in first_place and "estimated_leg_road_distance_km" in first_place,
          f"{first_place.get('estimated_leg_straight_line_km')} -> {first_place.get('estimated_leg_road_distance_km')}")
    check("distance_basis_note present", bool(multi_day.get("distance_basis_note")))
    check("cost_basis_note present", bool(multi_day.get("cost_basis_note")))

# --------------------------------------------------------------------------- #
# 9. Saved destinations (personalization integration)
# --------------------------------------------------------------------------- #
print("\n== 9. Saved destinations ==")
headers = register()
live = Catalogue.copy()
live["_id"] = [dest_id(r) for r in live.to_dict("records")]
savable = live[live["_id"] != ""].to_dict("records")
saved_ids = [str(savable[0]["_id"]), str(savable[1]["_id"])]
for sid in saved_ids:
    r = client.post("/api/personalization/event", headers=headers,
                    json={"destination_id": sid, "event_type": "save"})
    assert r.status_code == 200, r.text

guest_plan, _ = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2, "include_saved": True})
check("guest include_saved yields no saved ids", guest_plan.get("saved_destinations_available") == 0)

user_plan, status = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2,
                               "include_saved": True, "max_total_budget_mmk": 0}, headers=headers)
check("signed-in include_saved reads the account saves",
      status == 200 and user_plan.get("saved_destinations_available") == len(saved_ids),
      f"available={user_plan.get('saved_destinations_available')}")
check("saved destinations reported as a soft preference",
      user_plan.get("preferred_ids_requested") == len(saved_ids) or user_plan.get("saved_destinations_preferred") == len(saved_ids))
check("saved destinations are never forced by count alone",
      len(user_plan.get("preferred_ids_included", [])) <= len(saved_ids))

# excluded_saved_ids honours user opt-out
excluded_plan, _ = itinerary({"origin": "Yangon", "days": 3, "places_per_day": 2,
                              "include_saved": True, "excluded_saved_ids": saved_ids,
                              "max_total_budget_mmk": 0}, headers=headers)
check("excluded saved ids are dropped", excluded_plan.get("saved_destinations_preferred") == 0)

# --------------------------------------------------------------------------- #
# 10. Missing coordinate / cost scenarios (engine-level)
# --------------------------------------------------------------------------- #
print("\n== 10. Missing data scenarios ==")
no_coords = pd.DataFrame([
    {"name": "X", "destination_id": "MMX1", "region": "R", "category": "Nature",
     "budget": "Low", "match_score": 1.0, "latitude": None, "longitude": None}
])
res_no_coords = generate_itinerary(no_coords, days=2, places_per_day=2, origin="Yangon")
check("missing coordinates -> travel_data_unavailable",
      res_no_coords.get("travel_data_unavailable") is True and res_no_coords.get("feasible", True) is not True)

partial = get_all_destinations().copy()
partial = partial[pd.to_numeric(partial.get("latitude"), errors="coerce").notna()].head(40)
partial_nocost = partial.drop(columns=[c for c in (
    "estimated_accommodation_per_night_mmk", "estimated_food_per_day_mmk",
    "estimated_entrance_fee_mmk", "estimated_local_transport_per_day_mmk",
    "estimated_other_per_day_mmk") if c in partial.columns]).copy()
partial_nocost["match_score"] = 1.0
res_nocost = generate_itinerary(partial_nocost, days=2, places_per_day=2, origin="Yangon", max_total_budget_mmk=0)
check("missing cost columns handled without error", isinstance(res_nocost, dict) and "feasible" in res_nocost,
      f"feasible={res_nocost.get('feasible')}")
if res_nocost.get("feasible"):
    cb = res_nocost.get("cost_breakdown", {})
    check("missing cost columns default to zero (transport stays distance-based)",
          all(cb.get(k, 0) == 0 for k in ("accommodation_mmk", "food_mmk", "entrance_mmk",
                                          "local_transport_mmk", "other_mmk")),
          f"transport={cb.get('transport_mmk')}")

# --------------------------------------------------------------------------- #
# 11. Backward compatibility + validation
# --------------------------------------------------------------------------- #
print("\n== 11. Backward compatibility & validation ==")
legacy, status = itinerary({"query": "ပုဂံ (Bagan)", "origin": "Yangon", "days": 3,
                            "places_per_day": 2, "budget": "All", "category": "All"})
check("legacy payload (original fields only) works", status == 200 and "days" in legacy)
bad, status = itinerary({"origin": "Atlantis"})
check("invalid origin rejected with 422", status == 422)

# --------------------------------------------------------------------------- #
# Summary
# --------------------------------------------------------------------------- #
passed = sum(1 for row in REPORT if row["status"] == "PASS")
failed = len(REPORT) - passed
print(f"\nPhase 2.11 itinerary checks: {passed}/{len(REPORT)} passed")

reports_dir = ROOT / "reports"
reports_dir.mkdir(exist_ok=True)
out = reports_dir / "phase2_11_itinerary_audit.json"
out.write_text(json.dumps({
    "passed": passed, "failed": failed, "checks": REPORT, "samples": SAMPLES,
}, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"JSON report: {out}")

sys.exit(0 if failed == 0 else 1)
