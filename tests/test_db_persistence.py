"""Database persistence, seed initialisation and backup endpoint tests.

Run:  python -m pytest tests -q
Uses temporary files only; never touches database/travel_project.db contents.
"""
import hashlib
import importlib
import io
import os
import sqlite3
import sys

import pytest
from PIL import Image

from src import database as dbmod


ADMIN_PW = "correct-horse-battery-1"


def _make_db(path, value):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE IF NOT EXISTS marker(v TEXT)")
    conn.execute("INSERT INTO marker VALUES (?)", (value,))
    conn.commit()
    conn.close()


def _sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def _values(path):
    conn = sqlite3.connect(path)
    try:
        return [r[0] for r in conn.execute("SELECT v FROM marker")]
    finally:
        conn.close()


# --- seed initialisation ---------------------------------------------------

def test_first_run_seeds_from_committed_database(tmp_path):
    seed = tmp_path / "seed.db"
    _make_db(seed, "seed")
    live = tmp_path / "data" / "live.db"  # parent directory does not exist yet
    assert dbmod.ensure_database(str(live), str(seed)) == "seeded"
    assert _values(live) == ["seed"]
    assert _values(seed) == ["seed"]  # seed untouched
    assert not [p for p in live.parent.iterdir() if p.name.endswith(".tmp")]


def test_existing_database_is_never_overwritten(tmp_path):
    seed = tmp_path / "seed.db"
    _make_db(seed, "seed")
    live = tmp_path / "live.db"
    _make_db(live, "production-data")
    before = _sha(live)
    for _ in range(3):
        assert dbmod.ensure_database(str(live), str(seed)) == "existing"
    assert _sha(live) == before
    assert _values(live) == ["production-data"]


def test_seed_is_idempotent_and_keeps_later_writes(tmp_path):
    seed = tmp_path / "seed.db"
    _make_db(seed, "seed")
    live = tmp_path / "live.db"
    assert dbmod.ensure_database(str(live), str(seed)) == "seeded"
    _make_db(live, "written-after-seed")
    assert dbmod.ensure_database(str(live), str(seed)) == "existing"
    assert _values(live) == ["seed", "written-after-seed"]


def test_missing_seed_reports_missing_and_creates_nothing(tmp_path):
    live = tmp_path / "live.db"
    assert dbmod.ensure_database(str(live), str(tmp_path / "nope.db")) == "missing"
    assert not live.exists()


def test_same_path_as_seed_is_left_alone(tmp_path):
    seed = tmp_path / "seed.db"
    _make_db(seed, "seed")
    before = _sha(seed)
    assert dbmod.ensure_database(str(seed), str(seed)) == "existing"
    assert _sha(seed) == before


# --- backend wiring + backup endpoint -------------------------------------

@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    live = tmp_path / "vol" / "travel_project.db"
    monkeypatch.setenv("DB_PATH", str(live))
    image_dir = tmp_path / "persistent-images"
    monkeypatch.setenv("SMARTDESTINATION_IMAGE_DIR", str(image_dir))
    monkeypatch.setenv("SMARTDESTINATION_SESSION_SECRET", "test-secret")
    monkeypatch.setenv("SMARTDESTINATION_ADMIN_PASSWORD", ADMIN_PW)
    monkeypatch.delenv("SMARTDESTINATION_PERSONALIZATION_DB", raising=False)
    for name in ("src.database", "backend.personalization", "backend.main"):
        sys.modules.pop(name, None)
    main = importlib.import_module("backend.main")
    yield TestClient(main.app), live, main
    for name in ("src.database", "backend.personalization", "backend.main"):
        sys.modules.pop(name, None)


def _login(c):
    r = c.post("/api/admin/login", json={"username": "admin", "password": ADMIN_PW})
    assert r.status_code == 200
    return {"X-Admin-Token": r.json()["token"]}


def test_all_backend_code_uses_db_path_override(client):
    c, live, main = client
    from backend import personalization
    from src import database

    assert database.DB_PATH == str(live)
    assert main.DB_PATH == str(live)
    assert str(personalization.DB_PATH) == str(live)
    assert c.get("/api/health").json()["destination_count"] > 0  # seeded copy works
    assert live.exists()
    # The committed seed must not have been modified by using the override.
    assert not os.path.samefile(live, database.SEED_DB_PATH)


def test_backup_requires_authentication(client):
    c, live, _ = client
    assert c.get("/api/admin/backup").status_code == 401
    assert c.get("/api/admin/backup", headers={"X-Admin-Token": "garbage.token"}).status_code == 401


def test_backup_rejects_non_admin_user(client):
    c, live, _ = client
    reg = c.post("/api/auth/register", json={"username": "plainuser", "password": "longenough1"})
    assert reg.status_code == 200
    r = c.get("/api/admin/backup", headers={"X-Admin-Token": reg.json()["token"]})
    assert r.status_code == 403


def test_backup_returns_valid_sqlite_snapshot(client, tmp_path):
    c, live, _ = client
    headers = _login(c)
    r = c.get("/api/admin/backup", headers=headers)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    assert "travel_project_" in r.headers["content-disposition"]
    assert r.content[:16] == b"SQLite format 3\x00"
    out = tmp_path / "restored.db"
    out.write_bytes(r.content)
    conn = sqlite3.connect(out)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        n = conn.execute("SELECT COUNT(*) FROM destinations").fetchone()[0]
        assert n == c.get("/api/health").json()["destination_count"]
        assert conn.execute("SELECT COUNT(*) FROM admin_users").fetchone()[0] >= 1
    finally:
        conn.close()
    # Source database is unchanged by taking a backup and no temp files linger.
    import tempfile
    assert not [p for p in os.listdir(tempfile.gettempdir()) if p.startswith("sd-backup-")]


def test_backup_is_not_exposed_through_static_media(client):
    c, live, _ = client
    for path in ("/media/images/../../database/travel_project.db", "/media/images/travel_project.db",
                 "/database/travel_project.db"):
        assert c.get(path).status_code in (404, 400)


# --- image upload: persistent local storage or optional GitHub storage -----

def _png(w=2400, h=1800):
    buf = io.BytesIO()
    # Stays under the 5 MB upload limit while being larger than the 1600px optimisation cap.
    Image.effect_noise((w, h), 4).convert("L").save(buf, "PNG", compress_level=9)
    return buf.getvalue()


def test_upload_requires_admin(client):
    c, *_ = client
    r = c.post("/api/admin/images", files={"files": ("a.png", _png(400, 300), "image/png")})
    assert r.status_code == 401


def test_upload_saves_to_configured_persistent_directory_without_github(client, monkeypatch):
    c, *_ = client
    from backend import main
    IMAGES_DIR = main.IMAGES_DIR
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    monkeypatch.delenv("GITHUB_IMAGE_BRANCH", raising=False)
    r = c.post("/api/admin/images", headers=_login(c),
               files={"files": ("a.png", _png(400, 300), "image/png")})
    assert r.status_code == 200, r.text
    item = r.json()["images"][0]
    assert item["url"].startswith("/media/images/")
    assert item["path"].startswith("data/images/")
    saved = os.path.join(IMAGES_DIR, item["name"])
    assert os.path.isfile(saved)
    assert main._image_status(item["path"]) == "local"
    with Image.open(saved) as image:
        assert image.format == "JPEG"
        assert max(image.size) <= 1600
    assert c.get(item["url"]).status_code == 200


def test_upload_optimises_and_commits_once_to_image_branch(client, monkeypatch):
    c, *_ = client
    from backend import github_images as gi

    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "secret-token-value")
    monkeypatch.setenv("GITHUB_BRANCH", "main")
    monkeypatch.setenv("GITHUB_IMAGE_BRANCH", "image-storage")
    calls = []

    def fake_commit(files, message):
        calls.append(files)
        return list(files)

    monkeypatch.setattr(gi, "commit_files", fake_commit)
    big = _png()
    r = c.post("/api/admin/images", headers=_login(c), files=[
        ("files", ("a.png", big, "image/png")),
        ("files", ("b.png", _png(1000, 800), "image/png")),
    ])
    assert r.status_code == 200, r.text
    assert len(calls) == 1 and len(calls[0]) == 2  # one commit for the whole batch
    for item in r.json()["images"]:
        assert item["url"].startswith("https://raw.githubusercontent.com/owner/repo/image-storage/data/images/uploads/")
        assert "secret-token-value" not in item["url"]
    first = next(iter(calls[0].values()))
    with Image.open(io.BytesIO(first)) as im:
        assert max(im.size) <= 1600 and im.format == "JPEG"
    assert len(first) < len(big)


def test_github_commit_flow_single_commit_skips_existing_and_hides_token(monkeypatch):
    from backend import github_images as gi

    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "secret-token-value")
    monkeypatch.setenv("GITHUB_IMAGE_BRANCH", "image-storage")
    log = []

    def fake(method, path, payload=None, ok_404=False):
        log.append((method, path))
        if path.startswith("/git/ref/heads/image-storage"):
            return {"object": {"sha": "head1"}}
        if path.startswith("/contents/"):
            return {} if "exists" in path else None
        if path == "/git/commits/head1":
            return {"tree": {"sha": "tree0"}}
        if path == "/git/blobs":
            return {"sha": "blob1"}
        if path == "/git/trees":
            return {"sha": "tree1"}
        if path == "/git/commits":
            return {"sha": "commit1"}
        return {}

    monkeypatch.setattr(gi, "_request", fake)
    gi.commit_files({"data/images/uploads/new1.jpg": b"a", "data/images/uploads/new2.jpg": b"b",
                     "data/images/uploads/exists.jpg": b"c"}, "msg")
    assert [m for m, p in log if p == "/git/commits"] == ["POST"]  # exactly one commit
    assert sum(1 for m, p in log if p == "/git/blobs") == 2  # existing file not re-uploaded
    assert ("PATCH", "/git/refs/heads/image-storage") in log

    log.clear()
    gi.commit_files({"data/images/uploads/exists.jpg": b"c"}, "msg")
    assert not [1 for m, p in log if p in ("/git/commits", "/git/blobs")]  # nothing new -> no commit



def test_image_storage_fails_closed_without_explicit_separate_branch(monkeypatch):
    from backend import github_images as gi

    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "secret-token-value")
    monkeypatch.setenv("GITHUB_BRANCH", "main")
    monkeypatch.delenv("GITHUB_IMAGE_BRANCH", raising=False)
    assert gi.is_configured() is False
    with pytest.raises(gi.GitHubStorageError):
        gi.commit_files({"data/images/uploads/x.jpg": b"x"}, "test")

    monkeypatch.setenv("GITHUB_IMAGE_BRANCH", "main")
    assert gi.is_configured() is False


def test_image_storage_accepts_only_explicit_non_deployment_branch(monkeypatch):
    from backend import github_images as gi

    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_TOKEN", "secret-token-value")
    monkeypatch.setenv("GITHUB_BRANCH", "main")
    monkeypatch.setenv("GITHUB_IMAGE_BRANCH", "image-storage")
    assert gi.is_configured() is True


def test_admin_destination_crud_round_trip_and_owned_image_cleanup(client):
    c, live, main = client
    token = _login(c)
    headers = {"X-Admin-Token": token["X-Admin-Token"]}
    import uuid
    source_id = "ZZ-CRUD-" + uuid.uuid4().hex[:12].upper()
    payload = {
        "name": "Temporary CRUD Regression Destination",
        "region": "Yangon Region",
        "town_or_area": "Kyauktan",
        "category": "Nature",
        "description": "Temporary automated CRUD regression test.",
        "latitude": "16.82",
        "longitude": "96.13",
        "budget": "Medium",
        "recommended_days": 2,
        "best_season": "November",
        "opening_hours": "08:00-17:00",
        "entrance_fee_status": "Free",
        "transport_options": "Taxi",
        "planning_guidance": "Temporary test record.",
        "image_path": "[]",
        "source_destination_id": source_id,
    }

    created = c.post("/api/admin/destinations", json=payload, headers=headers)
    assert created.status_code == 200, created.text
    destination_id = created.json()["id"]
    assert created.json()["destination"]["source_destination_id"] == source_id

    read = c.get(f"/api/destinations/{destination_id}")
    assert read.status_code == 200
    assert read.json()["name"] == payload["name"]

    updated = c.put(
        f"/api/admin/destinations/{destination_id}",
        json={
            "name": "Temporary CRUD Regression Destination Updated",
            "region": "Bago Region",
            "town_or_area": "Pyay",
            "latitude": "18.82",
            "longitude": "95.22",
            "recommended_days": 3,
        },
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["destination"]["name"].endswith("Updated")
    assert updated.json()["destination"]["state_region"] == "Bago Region"

    image_response = c.post(
        "/api/admin/images",
        headers=headers,
        files={"files": ("crud-test.png", _png(400, 300), "image/png")},
    )
    assert image_response.status_code == 200, image_response.text
    image = image_response.json()["images"][0]
    image_file = os.path.join(main.IMAGES_DIR, image["name"])
    assert os.path.isfile(image_file)

    attached = c.put(
        f"/api/admin/destinations/{destination_id}",
        json={"image_path": image["path"]},
        headers=headers,
    )
    assert attached.status_code == 200, attached.text
    assert main._image_status(image["path"]) == "local"

    deleted = c.delete(f"/api/admin/destinations/{destination_id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["success"] is True
    assert image["name"] in deleted.json()["removed_local_images"]
    assert not os.path.exists(image_file)
    assert c.get(f"/api/destinations/{destination_id}").status_code == 404
