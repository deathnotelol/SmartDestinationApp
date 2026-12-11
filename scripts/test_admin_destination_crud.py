"""End-to-end admin destination CRUD regression test.

Run from the repository root while the FastAPI backend is running:

    .venv\\Scripts\\python.exe scripts\\test_admin_destination_crud.py

The test creates one temporary destination, verifies create/read/update/delete,
checks duplicate and required-field handling, and cleans up every record and
file it creates. It never edits an existing destination.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "travel_project.db"
IMAGES_DIR = ROOT / "data" / "images"
BASE_URL = os.getenv("SMARTDESTINATION_API_URL", "http://127.0.0.1:8000").rstrip("/")
USERNAME = os.getenv("SMARTDESTINATION_ADMIN_USER", "admin")
PASSWORD = os.getenv("SMARTDESTINATION_ADMIN_PASSWORD", "password")

passed = 0
failed = 0
failures: list[str] = []


def check(label: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"PASS  {label}")
    else:
        failed += 1
        failures.append(label + (f" — {detail}" if detail else ""))
        print(f"FAIL  {label}" + (f" — {detail}" if detail else ""))


def call(method: str, path: str, body: dict | None = None, token: str | None = None):
    payload = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        BASE_URL + path,
        data=payload,
        method=method,
        headers={
            "Content-Type": "application/json",
            **({"X-Admin-Token": token} if token else {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {"detail": raw}
        return exc.code, data


def admin_count(token: str) -> int:
    status, data = call("GET", "/api/admin/destinations", token=token)
    if status != 200:
        raise RuntimeError(f"Could not load admin catalogue: {status} {data}")
    return int(data.get("count", 0))


def existing_row(destination_id: int | None = None) -> dict:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        if destination_id is None:
            row = conn.execute("SELECT id FROM destinations ORDER BY id LIMIT 1").fetchone()
            destination_id = int(row["id"]) if row else 1
        row = conn.execute("SELECT * FROM destinations WHERE id=?", (destination_id,)).fetchone()
        if not row:
            return {}
        record = dict(row)
        # Cost estimates are refreshed in bulk by init_db, so compare the
        # stable catalogue fields instead of the whole derived-cost row.
        keys = (
            "id", "name", "destination_name", "region", "state_region",
            "town_or_area", "category", "description", "image_path",
            "source_destination_id", "latitude", "longitude", "recommended_days",
        )
        return {key: record.get(key) for key in keys}
    finally:
        conn.close()


def cleanup(token: str, source_id: str, destination_id: int | None) -> None:
    if destination_id:
        call("DELETE", f"/api/admin/destinations/{destination_id}", {}, token)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("DELETE FROM destination_aliases WHERE source_destination_id=?", (source_id,))
        conn.execute("DELETE FROM live_user_events WHERE destination_id=?", (source_id,))
        conn.execute("DELETE FROM destinations WHERE source_destination_id=?", (source_id,))
        conn.commit()
    finally:
        conn.close()
    for suffix in (".jpg", ".jpeg", ".png", ".webp"):
        (IMAGES_DIR / f"{source_id}{suffix}").unlink(missing_ok=True)


def main() -> int:
    stamp = time.strftime("%Y%m%d%H%M%S")
    source_id = f"ZZ-TEST-{stamp}"
    name = f"ZZ CRUD Test {stamp}"
    updated_name = name + " Updated"
    temp_image = IMAGES_DIR / f"{source_id}.jpg"
    destination_id: int | None = None

    status, login = call("POST", "/api/admin/login", {"username": USERNAME, "password": PASSWORD})
    check("Admin login succeeds", status == 200 and bool(login.get("token")), f"{status} {login}")
    token = login.get("token", "")
    if not token:
        return 1

    baseline = admin_count(token)
    existing = existing_row()
    check("Existing destination snapshot is available", bool(existing), "no existing destination found")

    valid_payload = {
        "name": name,
        "region": "Yangon Region",
        "town_or_area": "Kyauktan",
        "category": "Nature",
        "description": "Temporary automated CRUD test.",
        "latitude": "16.82",
        "longitude": "96.13",
        "budget": "Medium",
        "recommended_days": 2,
        "best_season": "November",
        "opening_hours": "08:00–17:00",
        "entrance_fee_status": "Free",
        "transport_options": "Taxi",
        "planning_guidance": "Temporary test record.",
        "image_path": "[]",
        "source_destination_id": source_id,
    }

    try:
        # Required-field validation.
        missing_name = dict(valid_payload)
        missing_name.pop("name")
        status, data = call("POST", "/api/admin/destinations", missing_name, token)
        check("Create rejects missing name", status == 422 and "name" in str(data).lower(), f"{status} {data}")

        missing_region = dict(valid_payload)
        missing_region.pop("region")
        status, data = call("POST", "/api/admin/destinations", missing_region, token)
        check("Create rejects missing region", status == 422 and "region" in str(data).lower(), f"{status} {data}")

        missing_town = dict(valid_payload)
        missing_town.pop("town_or_area")
        status, data = call("POST", "/api/admin/destinations", missing_town, token)
        check("Create rejects missing township", status == 422 and "town" in str(data).lower(), f"{status} {data}")

        missing_coords = dict(valid_payload)
        missing_coords.pop("latitude")
        status, data = call("POST", "/api/admin/destinations", missing_coords, token)
        check("Create rejects missing coordinates", status == 422, f"{status} {data}")

        bad_coords = dict(valid_payload)
        bad_coords["latitude"] = "99"
        status, data = call("POST", "/api/admin/destinations", bad_coords, token)
        check("Create rejects coordinates outside Myanmar", status == 422, f"{status} {data}")

        bad_days = dict(valid_payload)
        bad_days["recommended_days"] = 0
        status, data = call("POST", "/api/admin/destinations", bad_days, token)
        check("Create rejects invalid recommended days", status == 422, f"{status} {data}")

        # Create.
        status, created = call("POST", "/api/admin/destinations", valid_payload, token)
        destination_id = int(created.get("id") or 0) or None
        check("Create succeeds", status == 200 and bool(destination_id), f"{status} {created}")
        destination = created.get("destination") or {}
        check("Create preserves supplied unique ID", destination.get("source_destination_id") == source_id, str(destination.get("source_destination_id")))
        check("Create mirrors name into destination_name", destination.get("destination_name") == name, str(destination.get("destination_name")))
        check("Create mirrors region into state_region", destination.get("state_region") == "Yangon Region", str(destination.get("state_region")))
        check("Create stores township", destination.get("town_or_area") == "Kyauktan", str(destination.get("town_or_area")))

        status, detail = call("GET", f"/api/destinations/{destination_id}")
        check("Read by internal ID works", status == 200 and detail.get("name") == name, f"{status} {detail.get('name')}")

        status, public = call("GET", "/api/destinations?q=" + urllib.parse.quote(name))
        names = [row.get("name") for row in public.get("results", [])]
        check("New destination is visible in public catalogue", status == 200 and name in names, str(names[:5]))

        status, admin_list = call("GET", "/api/admin/destinations", token=token)
        admin_ids = [row.get("id") for row in admin_list.get("results", [])]
        check("New destination is visible in admin table", status == 200 and destination_id in admin_ids)

        # Duplicate handling.
        status, data = call("POST", "/api/admin/destinations", valid_payload, token)
        check("Duplicate name is rejected", status == 409 and "already exists" in str(data).lower(), f"{status} {data}")

        duplicate_id_payload = dict(valid_payload)
        duplicate_id_payload["name"] = name + " Other"
        status, data = call("POST", "/api/admin/destinations", duplicate_id_payload, token)
        check("Duplicate destination ID is rejected", status == 409 and "already in use" in str(data).lower(), f"{status} {data}")

        # Update.
        update_payload = {
            "name": updated_name,
            "region": "Bago Region",
            "town_or_area": "Pyay",
            "latitude": "18.82",
            "longitude": "95.22",
            "description": "Updated by automated CRUD test.",
            "recommended_days": 3,
        }
        status, updated = call("PUT", f"/api/admin/destinations/{destination_id}", update_payload, token)
        updated_destination = updated.get("destination") or {}
        check("Update succeeds", status == 200 and updated.get("success") is True, f"{status} {updated}")
        check("Update changes name", updated_destination.get("name") == updated_name, str(updated_destination.get("name")))
        check("Update mirrors destination_name", updated_destination.get("destination_name") == updated_name, str(updated_destination.get("destination_name")))
        check("Update changes region/state", updated_destination.get("region") == "Bago Region" and updated_destination.get("state_region") == "Bago Region", f"{updated_destination.get('region')} / {updated_destination.get('state_region')}")
        check("Update changes township", updated_destination.get("town_or_area") == "Pyay", str(updated_destination.get("town_or_area")))
        check("Update changes coordinates", float(updated_destination.get("latitude")) == 18.82 and float(updated_destination.get("longitude")) == 95.22)

        status, public = call("GET", "/api/destinations?q=" + urllib.parse.quote(updated_name))
        names = [row.get("name") for row in public.get("results", [])]
        check("Updated destination is visible in public catalogue", status == 200 and updated_name in names, str(names[:5]))

        # Attach a local image, alias and interaction, then verify delete cleanup.
        from PIL import Image

        Image.new("RGB", (640, 480), (28, 92, 64)).save(temp_image, "JPEG")
        status, data = call("PUT", f"/api/admin/destinations/{destination_id}", {"image_path": f"data/images/{source_id}.jpg"}, token)
        check("Temporary local image can be attached", status == 200, f"{status} {data}")

        conn = sqlite3.connect(DB_PATH)
        try:
            conn.execute(
                "INSERT INTO destination_aliases(source_destination_id, language_code, alias, normalized_alias, destination_db_id) VALUES(?,?,?,?,?)",
                (source_id, "en", name, name.lower(), destination_id),
            )
            conn.execute(
                "INSERT INTO live_user_events(user_id, destination_id, event_type, is_synthetic) VALUES(?,?,?,?)",
                ("test_crud_user", source_id, "like", 0),
            )
            conn.commit()
        finally:
            conn.close()

        # Delete.
        status, deleted = call("DELETE", f"/api/admin/destinations/{destination_id}", {}, token)
        check("Delete succeeds", status == 200 and deleted.get("success") is True, f"{status} {deleted}")
        check("Delete removes its local image", source_id + ".jpg" in (deleted.get("removed_local_images") or []), str(deleted.get("removed_local_images")))
        check("Delete removes the local image file", not temp_image.exists(), str(temp_image))
        destination_id = None

        status, data = call("GET", f"/api/destinations/{created.get('id')}")
        check("Deleted destination is no longer readable", status == 404, f"{status} {data}")

        status, public = call("GET", "/api/destinations?q=" + urllib.parse.quote(updated_name))
        names = [row.get("name") for row in public.get("results", [])]
        check("Deleted destination is gone from public catalogue", updated_name not in names, str(names[:5]))

        conn = sqlite3.connect(DB_PATH)
        try:
            alias_count = conn.execute("SELECT COUNT(*) FROM destination_aliases WHERE source_destination_id=?", (source_id,)).fetchone()[0]
            event_count = conn.execute("SELECT COUNT(*) FROM live_user_events WHERE destination_id=?", (source_id,)).fetchone()[0]
            row = conn.execute("SELECT id FROM destinations WHERE id=?", (created.get("id"),)).fetchone()
        finally:
            conn.close()
        check("Delete removes related aliases", alias_count == 0, str(alias_count))
        check("Delete removes related interaction events", event_count == 0, str(event_count))
        check("Delete removes the database row", row is None)

        after = admin_count(token)
        check("Catalogue row count returns to baseline", after == baseline, f"{baseline} -> {after}")

        after_existing = existing_row(existing.get("id"))
        check("Existing destination row is unchanged", after_existing == existing)

        status, data = call("DELETE", f"/api/admin/destinations/{created.get('id')}", {}, token)
        check("Second delete returns 404", status == 404, f"{status} {data}")

        # Upload validation: an HTML file disguised as an image must be rejected.
        boundary = "----SmartDestinationCRUDTest"
        body = (
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="files"; filename="fake.jpg"\r\n'
            "Content-Type: image/jpeg\r\n\r\n"
            "<html><body>not an image</body></html>\r\n"
            f"--{boundary}--\r\n"
        ).encode("utf-8")
        request = urllib.request.Request(
            BASE_URL + "/api/admin/images",
            data=body,
            method="POST",
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "X-Admin-Token": token,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                upload_status = response.status
        except urllib.error.HTTPError as exc:
            upload_status = exc.code
        check("Upload rejects fake image bytes", upload_status == 422, str(upload_status))
    finally:
        cleanup(token, source_id, destination_id)

    print(f"\n{passed} passed, {failed} failed")
    if failures:
        print("Failures:")
        for item in failures:
            print(" -", item)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
