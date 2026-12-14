"""Bilingual destination-search audit (English + Burmese).

Checks the home-page search contract implemented by
:mod:`src.destination_search` and exposed through ``POST /api/recommendations``:

* exact destination names rank first,
* exact Burmese aliases resolve to the same destination id as the English name,
* partial-name, township/city and region tiers keep their geographic scope,
* unknown place names return a clearly-labelled empty result instead of
  unrelated destinations,
* the same destination is never returned twice,
* warm-query latency is measured.

It also prints the audited alias gaps from ``destination_aliases``. Gaps are
reported, never filled with invented translations.
"""
from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from backend.main import app
from src.database import get_all_destinations, get_connection
from src.destination_search import mapping_gaps

client = TestClient(app)
LIMIT = 20
failures: list[str] = []
timings: list[tuple[str, float]] = []
payloads: dict[str, dict] = {}


def check(name: str, condition: bool, detail: object = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"{status} | {name}" + (f" | {detail}" if detail != "" else ""))
    if not condition:
        failures.append(name)


def search(query: str) -> dict:
    started = time.perf_counter()
    response = client.post(
        "/api/recommendations",
        json={"query": query, "limit": LIMIT},
    )
    elapsed_ms = (time.perf_counter() - started) * 1000
    if response.status_code != 200:
        raise AssertionError(f"{query!r} -> HTTP {response.status_code}: {response.text}")
    payload = response.json()
    payloads[query] = payload
    timings.append((query, elapsed_ms))
    return payload


def first(payload: dict) -> dict:
    results = payload.get("results") or []
    return results[0] if results else {}


def ids(payload: dict) -> list[str]:
    return [str(row.get("id")) for row in (payload.get("results") or [])]


def names(payload: dict) -> list[str]:
    return [
        str(row.get("destination_name") or row.get("name") or "").strip().casefold()
        for row in (payload.get("results") or [])
    ]


def tiers(payload: dict) -> list[int]:
    return [int(row.get("match_tier", 99)) for row in (payload.get("results") or [])]


frame = get_all_destinations()
if frame.empty:
    print("ERROR: destination database is empty; run python src/import_dataset.py")
    raise SystemExit(2)

by_name = {
    str(row["destination_name"]).strip().casefold(): str(int(row["id"]))
    for _, row in frame.iterrows()
    if str(row.get("destination_name") or "").strip()
}


def destination_id(name: str) -> str:
    return by_name[name.casefold()]


connection = get_connection()
try:
    alias_rows = connection.execute(
        "SELECT destination_db_id, alias FROM destination_aliases "
        "WHERE language_code = 'my' ORDER BY length(alias) ASC"
    ).fetchall()
finally:
    connection.close()

alias_by_id: dict[str, str] = {}
for row in alias_rows:
    alias_by_id.setdefault(str(row["destination_db_id"]), str(row["alias"]).strip())

# --------------------------------------------------------------------------- #
# Warm-up / cold-start latency
# --------------------------------------------------------------------------- #
print("=== Latency ===")
cold_started = time.perf_counter()
client.post("/api/recommendations", json={"query": "Mandalay", "limit": 5})
cold_ms = (time.perf_counter() - cold_started) * 1000
print(f"cold first request (index + direct search): {cold_ms:.0f} ms")

semantic_started = time.perf_counter()
client.post("/api/recommendations", json={"query": "honeymoon", "limit": 5})
semantic_first_ms = (time.perf_counter() - semantic_started) * 1000
print(f"first semantic request (one-time model/vector load): {semantic_first_ms:.0f} ms")
timings.clear()

# --------------------------------------------------------------------------- #
# 1. Exact English destination names
# --------------------------------------------------------------------------- #
print("\n=== 1. Exact English names ===")
EXACT_NAMES = [
    "Shwedagon Pagoda",
    "Inle Lake",
    "Mandalay Hill",
    "Mount Popa",
]
for name in EXACT_NAMES:
    payload = search(name)
    top = first(payload)
    check(
        f"exact name ranks first: {name}",
        top.get("destination_name") == name and top.get("match_type") == "exact_name",
        f"id={top.get('id')} type={top.get('match_type')}",
    )
    check(
        f"exact name id matches catalogue: {name}",
        ids(payload)[:1] == [destination_id(name)],
        ids(payload)[:1],
    )
    check(
        f"tiers are ascending for exact query: {name}",
        tiers(payload) == sorted(tiers(payload)),
        tiers(payload)[:8],
    )

# --------------------------------------------------------------------------- #
# 2. Exact Burmese aliases resolve to the same destination id
# --------------------------------------------------------------------------- #
print("\n=== 2. Burmese alias parity ===")
for name in EXACT_NAMES:
    expected_id = destination_id(name)
    alias = alias_by_id.get(expected_id)
    if not alias:
        check(f"Burmese alias exists: {name}", False, "no alias row for this destination")
        continue
    english_payload = payloads.get(name) or search(name)
    alias_payload = search(alias)
    top = first(alias_payload)
    check(
        f"Burmese alias resolves to the same id: {alias} -> {name}",
        ids(alias_payload)[:1] == ids(english_payload)[:1] == [expected_id],
        f"alias_id={top.get('id')} english_id={ids(english_payload)[:1]}",
    )
    check(
        f"Burmese alias uses exact alias tier: {alias}",
        top.get("match_type") == "exact_alias",
        top.get("match_type"),
    )

# The two former orphan Bagan aliases were repaired to destination ID 21
# (Bagan Archaeological Zone). Verify they now resolve as exact aliases rather
# than only through the town scope.
for alias in ("ပုဂံ", "ပုဂံမြို့ဟောင်း"):
    payload = search(alias)
    check(
        f"repaired Bagan alias resolves as exact alias: {alias}",
        str(first(payload).get("id")) == destination_id("Bagan Archaeological Zone")
        and first(payload).get("match_type") == "exact_alias"
        and payload.get("scope_policy") == "strict_city_match",
        f"top={first(payload).get('id')} type={first(payload).get('match_type')} policy={payload.get('scope_policy')}",
    )

# --------------------------------------------------------------------------- #
# 3. Partial-name search
# --------------------------------------------------------------------------- #
print("\n=== 3. Partial names ===")
partial = search("Pagoda")
top = first(partial)
check(
    "partial query returns a partial-name match first",
    top.get("match_type") == "partial_name" and "pagoda" in str(
        top.get("destination_name") or top.get("name") or ""
    ).casefold(),
    f"{top.get('destination_name')} ({top.get('match_type')})",
)
check(
    "partial-name results stay above area/semantic tiers",
    all(tier <= 3 for tier in tiers(partial)),
    tiers(partial),
)

# --------------------------------------------------------------------------- #
# 4. Township / city scope
# --------------------------------------------------------------------------- #
print("\n=== 4. Township / city scope ===")
TOWN_CASES = {
    "Mandalay": {"Mandalay"},
    "Chaung Tha": {"Chaung Tha"},
    "ချောင်းသာ": {"Chaung Tha"},
    "Nyaung Shwe": {"Nyaungshwe"},
    "Kalaw": {"Kalaw"},
    "Bagan": {"Bagan", "Bagan (Nyaung-U)", "Nyaung-U"},
}
for query, allowed in TOWN_CASES.items():
    payload = search(query)
    towns = {
        str(row.get("town_or_area") or "").strip()
        for row in (payload.get("results") or [])
    }
    bad = sorted(town for town in towns if town not in allowed)
    check(
        f"township scope kept: {query}",
        bool(payload.get("results"))
        and not bad
        and payload.get("scope_policy") == "strict_city_match",
        f"towns={sorted(towns)} policy={payload.get('scope_policy')}",
    )

# --------------------------------------------------------------------------- #
# 5. Region scope
# --------------------------------------------------------------------------- #
print("\n=== 5. Region scope ===")
REGION_CASES = {
    "Mandalay Region": "Mandalay Region",
    "မန္တလေးတိုင်း": "Mandalay Region",
    "Shan State": "Shan State",
    "ရှမ်းပြည်နယ်": "Shan State",
    "Shan": "Shan State",
    "Ayeyarwady Region": "Ayeyarwady Region",
    "ဧရာဝတီတိုင်း": "Ayeyarwady Region",
    "Kayah": "Kayah State",
    "Kachin": "Kachin State",
}
for query, expected_region in REGION_CASES.items():
    payload = search(query)
    regions = {
        str(row.get("state_region") or "").strip()
        for row in (payload.get("results") or [])
    }
    check(
        f"region scope kept: {query}",
        bool(payload.get("results"))
        and regions == {expected_region}
        and payload.get("scope_policy") == "strict_region_match",
        f"regions={sorted(regions)} policy={payload.get('scope_policy')}",
    )

# --------------------------------------------------------------------------- #
# 6. Unknown place names and thematic queries
# --------------------------------------------------------------------------- #
print("\n=== 6. Unknown place names / thematic queries ===")
for query in ("Zzzznowhereville", "Atlantis", "zzzznowhereville", "Nowhereville"):
    payload = search(query)
    check(
        f"unknown place returns no unrelated results: {query}",
        payload.get("count") == 0
        and not payload.get("results")
        and payload.get("scope_policy") == "unknown_place",
        f"count={payload.get('count')} policy={payload.get('scope_policy')}",
    )

for query in ("beach", "honeymoon", "relaxing trip"):
    payload = search(query)
    check(
        f"thematic query still returns broad results: {query}",
        payload.get("count", 0) > 0
        and payload.get("scope_policy") != "unknown_place",
        f"count={payload.get('count')} policy={payload.get('scope_policy')}",
    )

# --------------------------------------------------------------------------- #
# 7. Duplicate cards
# --------------------------------------------------------------------------- #
print("\n=== 7. Duplicate results ===")
for query, payload in payloads.items():
    result_ids = ids(payload)
    result_names = names(payload)
    check(
        f"no duplicate destination ids: {query}",
        len(result_ids) == len(set(result_ids)),
        result_ids,
    )
    check(
        f"no duplicate destination names: {query}",
        len(result_names) == len(set(result_names)),
        result_names,
    )

# --------------------------------------------------------------------------- #
# 8. Alias gaps (reported, not invented)
# --------------------------------------------------------------------------- #
print("\n=== 8. Alias coverage gaps ===")
gaps = mapping_gaps()
print(f"destination_aliases language rows: all Burmese (my); reviewed English names live in destination_name.")
print(f"orphan alias rows returned by mapping_gaps(): {len(gaps)}")
for gap in gaps:
    print(
        "  orphan | alias={alias!r} destination_db_id={destination_db_id!r} "
        "source_destination_id={source_destination_id!r}".format(**gap)
    )
if not gaps:
    print("  no orphan aliases found")
check(
    "alias gaps are reported without inventing mappings",
    all(gap.get("kind") == "orphan_alias" for gap in gaps),
    len(gaps),
)

# --------------------------------------------------------------------------- #
# Latency summary
# --------------------------------------------------------------------------- #
warm_ms = [elapsed for _, elapsed in timings]
warm_ms.sort()
if warm_ms:
    p95_index = max(0, min(len(warm_ms) - 1, int(round(0.95 * (len(warm_ms) - 1)))))
    print("\n=== Warm latency ===")
    print(f"requests: {len(warm_ms)}")
    print(f"median:   {statistics.median(warm_ms):.0f} ms")
    print(f"p95:      {warm_ms[p95_index]:.0f} ms")
    print(f"max:      {warm_ms[-1]:.0f} ms")
    print(f"cold:     {cold_ms:.0f} ms (index/direct; excluded from warm stats)")
    print(f"first semantic: {semantic_first_ms:.0f} ms (one-time; excluded from warm stats)")

print("\n=== Summary ===")
if failures:
    print(f"FAILED checks: {len(failures)}")
    for failure in failures:
        print(f"  - {failure}")
    raise SystemExit(1)
print("All bilingual search checks passed.")
raise SystemExit(0)
