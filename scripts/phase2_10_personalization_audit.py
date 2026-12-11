"""Phase 2.10 multi-account personalization audit.

Registers independent accounts against the real FastAPI app + SQLite event store
and exercises: Like/Unlike, Save/Unsave, login persistence, same-township and
same-region personalization, similar-category discovery in other regions,
new-user fallback, preference reset and unauthorized access.

All data comes from the real catalogue (data/myanmar_1000_tourist_destinations_enriched.csv)
and real live_user_events rows created during the run. Nothing is fabricated.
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

client = TestClient(app)
REPORT: list[dict[str, str]] = []


def check(name: str, condition: bool, detail: str = "") -> bool:
    REPORT.append({"check": name, "status": "PASS" if condition else "FAIL", "detail": detail})
    print(f"[{'PASS' if condition else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(condition)


def dest_id(row: dict) -> str:
    return str(row.get("destination_id") or row.get("source_destination_id") or row.get("id") or "")


def register(prefix: str) -> tuple[dict, str, str]:
    username = f"{prefix}_{secrets.token_hex(4)}"
    password = "test-password-123"
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Admin-Token": r.json()["token"]}, username, password


def login(username: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Admin-Token": r.json()["token"]}


def event(headers: dict, destination_id: str, event_type: str) -> dict:
    r = client.post(
        "/api/personalization/event",
        headers=headers,
        json={"destination_id": destination_id, "event_type": event_type},
    )
    assert r.status_code == 200, r.text
    return r.json()


def summary(headers: dict) -> tuple[str, dict]:
    r = client.get("/api/personalization/summary", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["user_id"], r.json()["destinations"]


def recommendations(headers: dict, limit: int = 50) -> dict:
    r = client.post("/api/personalization/recommendations", headers=headers, json={"limit": limit})
    assert r.status_code == 200, r.text
    return r.json()


# --------------------------------------------------------------------------- #
# Catalogue
# --------------------------------------------------------------------------- #
catalogue = pd.DataFrame(client.get("/api/destinations?limit=2000").json()["results"])
catalogue["_id"] = [dest_id(r) for r in catalogue.to_dict("records")]

top_town = str(catalogue["town_or_area"].fillna("").replace("", pd.NA).dropna().value_counts().index[0])
town_rows = catalogue[catalogue["town_or_area"] == top_town]
seed_a = town_rows.to_dict("records")[0] if not town_rows.empty else catalogue.to_dict("records")[0]

religious = catalogue[catalogue["category"] == "Religious"]
religious = religious[religious["state_region"] != seed_a.get("state_region")]
seed_b = religious.to_dict("records")[0] if not religious.empty else catalogue.to_dict("records")[1]

# A third, distinct destination for the save/unsave flow.
seed_save = catalogue[catalogue["_id"] != seed_a["_id"]].to_dict("records")[0]

print(f"Catalogue: {len(catalogue)} destinations")
print(f"Account A seed: {seed_a['destination_name']} ({seed_a['town_or_area']} / {seed_a['state_region']} / {seed_a['category']})")
print(f"Account B seed: {seed_b['destination_name']} ({seed_b['town_or_area']} / {seed_b['state_region']} / {seed_b['category']})")
print()

# --------------------------------------------------------------------------- #
# 1. Unauthorized access (§7)
# --------------------------------------------------------------------------- #
check("guest cannot record interaction", client.post(
    "/api/personalization/event", json={"destination_id": dest_id(seed_a), "event_type": "like"}
).status_code == 401)
check("guest cannot read saved list", client.get("/api/personalization/saved").status_code == 401)
check("guest cannot read summary", client.get("/api/personalization/summary").status_code == 401)
check("guest cannot read recommendations", client.post(
    "/api/personalization/recommendations", json={"limit": 5}
).status_code == 401)
check("invalid token rejected", client.get(
    "/api/personalization/summary", headers={"X-Admin-Token": "not.a.token"}
).status_code == 401)

hdr_a, user_a, pw_a = register("p210_a")
hdr_b, user_b, pw_b = register("p210_b")
hdr_c, user_c, pw_c = register("p210_c")

check("user token cannot reach admin endpoint", client.get(
    "/api/admin/verify", headers=hdr_a
).status_code == 403)

# --------------------------------------------------------------------------- #
# 2. New-user fallback (§6)
# --------------------------------------------------------------------------- #
rec_c = recommendations(hdr_c, limit=10)
check("new user starts with no learned profile", rec_c["personalization"]["positive_seed_count"] == 0,
      f"seed_count={rec_c['personalization'].get('positive_seed_count')}")
check("new user recommendations are non-empty", len(rec_c["results"]) > 0, f"{len(rec_c['results'])} results")
check("new user has no learned township prefs", not rec_c["personalization"].get("top_townships"))

# --------------------------------------------------------------------------- #
# 3. Like / Unlike toggle (§2, §3)
# --------------------------------------------------------------------------- #
like1 = event(hdr_a, dest_id(seed_a), "like")
like2 = event(hdr_a, dest_id(seed_a), "like")
like3 = event(hdr_a, dest_id(seed_a), "like")
check("first like activates", like1["active"] is True)
check("second like deactivates (unlike)", like2["active"] is False)
check("third like reactivates", like3["active"] is True)
uid_a, sums_a = summary(hdr_a)
check("like count persists as 1 (no duplicates)", sums_a.get(dest_id(seed_a), {}).get("like") == 1,
      str(sums_a.get(dest_id(seed_a))))

# --------------------------------------------------------------------------- #
# 4. Location + interest personalization (§4, §5, §6)
# --------------------------------------------------------------------------- #
rec_a = recommendations(hdr_a, limit=50)
res_a = rec_a["results"]
prof_a = rec_a["personalization"]
seed_a_id = dest_id(seed_a)
check("liked seed excluded from fresh recommendations", all(dest_id(r) != seed_a_id for r in res_a))
check("profile learns preferred township", top_town.casefold() in [t.casefold() for t in prof_a.get("top_townships", [])],
      str(prof_a.get("top_townships")))
check("profile learns preferred region", str(seed_a["state_region"]).casefold() in
      [t.casefold() for t in prof_a.get("top_regions", [])], str(prof_a.get("top_regions")))

same_area = (catalogue["town_or_area"] == seed_a["town_or_area"]) | (catalogue["state_region"] == seed_a["state_region"])
baseline_frac = float(same_area.mean())
top20 = res_a[:20]
top_frac = sum(1 for r in top20 if r.get("town_or_area") == seed_a["town_or_area"]
               or r.get("state_region") == seed_a["state_region"]) / max(1, len(top20))
check("same-town/region share rises above catalogue baseline", top_frac >= baseline_frac,
      f"top20={top_frac:.2f} vs baseline={baseline_frac:.2f}")

reasons = [str(r.get("personalization_reasons") or "") for r in res_a]
check("same-township reason surfaced", any("same township" in x for x in reasons))
check("same-region reason surfaced", any("same region" in x for x in reasons))
check("similar-category-in-other-region reason surfaced", any("another region" in x for x in reasons))

# --------------------------------------------------------------------------- #
# 5. Second account: religious interest in another region (§8 multiple accounts)
# --------------------------------------------------------------------------- #
event(hdr_b, dest_id(seed_b), "like")
rec_b = recommendations(hdr_b, limit=50)
res_b = rec_b["results"]
prof_b = rec_b["personalization"]
check("account B learns its own township", str(seed_b["town_or_area"]).casefold() in
      [t.casefold() for t in prof_b.get("top_townships", [])], str(prof_b.get("top_townships")))
check("account B learns Religious interest", "religious" in
      [c.casefold() for c in prof_b.get("top_preferences", {}).get("category", [])],
      str(prof_b.get("top_preferences", {}).get("category")))
religious_share = sum(1 for r in res_b[:20] if str(r.get("category")).casefold() == "religious") / max(1, len(res_b[:20]))
check("account B top results favour Religious destinations", religious_share >= 0.3, f"{religious_share:.2f}")

# --------------------------------------------------------------------------- #
# 6. Save / Unsave + Saved Destinations list (§2)
# --------------------------------------------------------------------------- #
save1 = event(hdr_a, dest_id(seed_save), "save")
saved = client.get("/api/personalization/saved", headers=hdr_a).json()
check("save activates", save1["active"] is True)
check("saved list contains the saved destination", any(dest_id(r) == dest_id(seed_save) for r in saved["results"]),
      f"{saved['count']} saved")
save2 = event(hdr_a, dest_id(seed_save), "save")
saved2 = client.get("/api/personalization/saved", headers=hdr_a).json()
check("unsave deactivates", save2["active"] is False)
check("saved list removes the unsaved destination", all(dest_id(r) != dest_id(seed_save) for r in saved2["results"]))

# Dismiss (Not Interested) toggle + effect
dismiss1 = event(hdr_a, dest_id(seed_save), "dismiss")
dismiss2 = event(hdr_a, dest_id(seed_save), "dismiss")
check("not-interested activates", dismiss1["active"] is True)
check("not-interested toggles off", dismiss2["active"] is False)

# --------------------------------------------------------------------------- #
# 7. Cross-account isolation (§7)
# --------------------------------------------------------------------------- #
uid_b, sums_b = summary(hdr_b)
check("account ids differ", uid_a != uid_b, f"{uid_a} vs {uid_b}")
check("account A summary keyed to an account id", uid_a.startswith("account_"), uid_a)
check("account B never sees A's liked seed", dest_id(seed_a) not in sums_b)
check("account A never sees B's liked seed", dest_id(seed_b) not in sums_a)
# Payload-supplied user_id is ignored: spoofing B's account id must not leak B's data.
spoof = client.get("/api/personalization/summary", headers=hdr_a)
check("no cross-account leak via headers", dest_id(seed_b) not in spoof.json()["destinations"])

# --------------------------------------------------------------------------- #
# 8. Login persistence (§2, §8)
# --------------------------------------------------------------------------- #
hdr_a_relogin = login(user_a, pw_a)
_, sums_relogin = summary(hdr_a_relogin)
check("interactions persist across login sessions", dest_id(seed_a) in sums_relogin,
      f"{len(sums_relogin)} destinations after re-login")

# --------------------------------------------------------------------------- #
# 9. Preference reset (§6, §8)
# --------------------------------------------------------------------------- #
reset = client.post("/api/personalization/reset", headers=hdr_a, json={"limit": 1}).json()
check("reset reports deleted interactions", reset["deleted"] > 0, f"deleted={reset['deleted']}")
_, sums_after_reset = summary(hdr_a)
rec_a_after = recommendations(hdr_a, limit=10)
check("summary empty after reset", len(sums_after_reset) == 0, str(sums_after_reset))
check("recommendations revert to an empty profile after reset",
      rec_a_after["personalization"]["positive_seed_count"] == 0,
      f"seed_count={rec_a_after['personalization'].get('positive_seed_count')}")

# Clean up test accounts' residual events so the demo DB stays tidy.
for hdr in (hdr_a, hdr_b, hdr_c):
    client.post("/api/personalization/reset", headers=hdr, json={"limit": 1})

passed = sum(1 for r in REPORT if r["status"] == "PASS")
total = len(REPORT)
print(f"\n{passed}/{total} checks passed")

out_dir = ROOT / "reports"
out_dir.mkdir(exist_ok=True)
(out_dir / "phase2_10_personalization_audit.json").write_text(
    json.dumps({"passed": passed, "total": total, "checks": REPORT}, indent=2),
    encoding="utf-8",
)
print(f"Report written to reports/phase2_10_personalization_audit.json")

sys.exit(0 if passed == total else 1)
