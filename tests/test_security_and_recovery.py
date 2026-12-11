"""Admin bootstrap, session secret, CORS, backup role and image-recovery tests."""
import hashlib
import importlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from backend import image_recovery

ROOT = Path(__file__).resolve().parents[1]
GOOD_PW = "correct-horse-battery-1"


def _fresh_app(monkeypatch, tmp_path, admin_pw=GOOD_PW):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("DB_PATH", str(tmp_path / "vol" / "travel_project.db"))
    monkeypatch.setenv("SMARTDESTINATION_SESSION_SECRET", "test-secret")
    if admin_pw is None:
        monkeypatch.delenv("SMARTDESTINATION_ADMIN_PASSWORD", raising=False)
    else:
        monkeypatch.setenv("SMARTDESTINATION_ADMIN_PASSWORD", admin_pw)
    monkeypatch.delenv("SMARTDESTINATION_PERSONALIZATION_DB", raising=False)
    for name in ("src.database", "backend.personalization", "backend.main"):
        sys.modules.pop(name, None)
    main = importlib.import_module("backend.main")
    return TestClient(main.app), main


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    for name in ("src.database", "backend.personalization", "backend.main"):
        sys.modules.pop(name, None)


def _login(c, user="admin", pw=GOOD_PW):
    return c.post("/api/admin/login", json={"username": user, "password": pw})


def test_seed_default_admin_password_is_rejected_when_bootstrap_password_is_set(monkeypatch, tmp_path):
    c, _ = _fresh_app(monkeypatch, tmp_path)
    # The committed seed ships admin/password; it must be replaced, not usable.
    assert _login(c, pw="password").status_code == 401
    assert _login(c).status_code == 200


def test_no_default_admin_when_bootstrap_password_is_missing(monkeypatch, tmp_path):
    c, _ = _fresh_app(monkeypatch, tmp_path, admin_pw=None)
    for pw in ("password", "superadmin", "admin", ""):
        assert _login(c, pw=pw).status_code == 401
    conn = sqlite3.connect(tmp_path / "vol" / "travel_project.db")
    active = conn.execute("SELECT COUNT(*) FROM admin_users WHERE role IN ('admin','superadmin') AND is_active=1").fetchone()[0]
    assert active == 0  # seed's default admin was disabled; nothing created


@pytest.mark.parametrize("weak", ["password", "short1", "ADMIN"])
def test_weak_bootstrap_password_is_ignored(monkeypatch, tmp_path, weak):
    c, _ = _fresh_app(monkeypatch, tmp_path, admin_pw=weak)
    assert _login(c, pw=weak).status_code == 401
    assert _login(c, pw="password").status_code == 401


def test_existing_real_admin_password_is_never_changed(monkeypatch, tmp_path):
    c, main = _fresh_app(monkeypatch, tmp_path, admin_pw=None)
    main._init_admin_schema()  # make sure the DB is seeded and the table exists
    conn = sqlite3.connect(main.DB_PATH)
    real_hash = main._password_hash("my-own-real-password-9")
    conn.execute("INSERT INTO admin_users(username,password_hash,role) VALUES('owner',?, 'superadmin')", (real_hash,))
    conn.commit(); conn.close()
    main._ADMIN_BOOTSTRAPPED.clear()
    monkeypatch.setenv("SMARTDESTINATION_ADMIN_PASSWORD", "another-long-bootstrap-pw")
    main._init_admin_schema()
    conn = sqlite3.connect(main.DB_PATH)
    assert conn.execute("SELECT password_hash FROM admin_users WHERE username='owner'").fetchone()[0] == real_hash
    assert _login(c, "owner", "my-own-real-password-9").status_code == 200


def test_backup_is_superadmin_only(monkeypatch, tmp_path):
    c, _ = _fresh_app(monkeypatch, tmp_path)
    token = _login(c).json()["token"]
    h = {"X-Admin-Token": token}
    assert c.post("/api/admin/users", headers=h, json={"username": "second_admin", "password": "another-long-pass-2", "role": "admin"}).status_code in (200, 201)
    admin_token = _login(c, "second_admin", "another-long-pass-2").json()["token"]
    assert c.get("/api/admin/backup", headers={"X-Admin-Token": admin_token}).status_code == 403
    assert c.get("/api/admin/backup", headers=h).status_code == 200
    assert c.get("/api/admin/backup").status_code == 401


def test_session_secret_env_is_stable_and_railway_never_writes_a_file(monkeypatch, tmp_path):
    _, main = _fresh_app(monkeypatch, tmp_path)
    monkeypatch.setenv("SMARTDESTINATION_SESSION_SECRET", "stable-value")
    assert main._load_session_secret() == "stable-value"
    monkeypatch.delenv("SMARTDESTINATION_SESSION_SECRET")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "x")
    before = main._SESSION_SECRET_FILE.exists()
    a, b = main._load_session_secret(), main._load_session_secret()
    assert a != b and len(a) >= 32  # per-process random, not persisted
    assert main._SESSION_SECRET_FILE.exists() == before


def test_cors_allows_only_exact_origins(monkeypatch, tmp_path):
    c, main = _fresh_app(monkeypatch, tmp_path)
    cors = next(m for m in main.app.user_middleware if m.cls.__name__ == "CORSMiddleware")
    assert "allow_origin_regex" not in cors.kwargs or not cors.kwargs["allow_origin_regex"]
    ok = c.get("/api/health", headers={"Origin": "https://smart-destination-app.vercel.app"})
    assert ok.headers.get("access-control-allow-origin") == "https://smart-destination-app.vercel.app"
    for evil in ("https://smart-destination-evil.vercel.app", "https://evil.example"):
        r = c.get("/api/health", headers={"Origin": evil})
        assert "access-control-allow-origin" not in r.headers


# --- manifest recovery -----------------------------------------------------

def _recovery_fixture(tmp_path):
    root = tmp_path / "repo"
    (root / "data" / "supporting").mkdir(parents=True)
    (root / "data" / "images").mkdir(parents=True)
    (root / "data" / "images" / "a.jpg").write_bytes(b"x")
    (root / "data" / "images" / "orphan_unlisted.jpg").write_bytes(b"x")
    (root / "data/supporting/destination_images.csv").write_text(
        "destination_id,destination_name,image_path\n"
        "D1,Empty one,data/images/a.jpg\n"
        'D2,Has image,"https://raw.githubusercontent.com/o/r/image-storage/data/images/uploads/new.jpg"\n'
        "D3,Blocked only,https://thumb.wikimedia.org/x.jpg\n", encoding="utf-8-sig")
    db = tmp_path / "t.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE destinations(id INTEGER PRIMARY KEY, source_destination_id TEXT, name TEXT, image_path TEXT)")
    conn.executemany("INSERT INTO destinations VALUES(?,?,?,?)", [
        (1, "D1", "one", ""), (2, "D2", "two", '["data/images/existing.jpg"]'),
        (3, "D3", "three", None), (4, "D4", "four", "")])
    conn.commit(); conn.close()
    return root, db


def _images(db):
    conn = sqlite3.connect(db)
    try:
        return dict(conn.execute("SELECT id,image_path FROM destinations").fetchall())
    finally:
        conn.close()


def test_recovery_fills_only_empty_rows_and_is_idempotent(tmp_path):
    root, db = _recovery_fixture(tmp_path)
    before = _images(db)
    res = image_recovery.recover_image_links(str(db), root, remote_text="")
    after = _images(db)
    assert res["relinked"] == 1 and after[1] == json.dumps(["data/images/a.jpg"])
    assert after[2] == before[2]  # existing image value untouched
    assert after[3] == before[3] and after[4] == before[4]  # blocked-only / unlisted rows stay empty
    assert image_recovery.recover_image_links(str(db), root, remote_text="")["relinked"] == 0
    assert _images(db) == after


def test_recovery_dry_run_changes_nothing_and_never_links_unlisted_files(tmp_path):
    root, db = _recovery_fixture(tmp_path)
    before = _images(db)
    res = image_recovery.recover_image_links(str(db), root, dry_run=True, remote_text="")
    assert res["relinked"] == 1 and _images(db) == before
    image_recovery.recover_image_links(str(db), root, remote_text="")
    assert not any("orphan_unlisted" in str(v) for v in _images(db).values())


def test_image_branch_manifest_can_relink_uploaded_image(tmp_path):
    root, db = _recovery_fixture(tmp_path)
    remote = ("destination_id,destination_name,image_path\n"
              "D4,Four,https://raw.githubusercontent.com/o/r/image-storage/data/images/uploads/z.jpg\n")
    res = image_recovery.recover_image_links(str(db), root, remote_text=remote)
    assert res["relinked"] == 2
    assert "image-storage/data/images/uploads/z.jpg" in _images(db)[4]


def test_startup_recovery_can_be_disabled_and_never_crashes(monkeypatch, tmp_path):
    _, main = _fresh_app(monkeypatch, tmp_path)
    monkeypatch.setenv("SMARTDESTINATION_DISABLE_IMAGE_RECOVERY", "1")
    main._recover_image_links_on_startup()
    monkeypatch.delenv("SMARTDESTINATION_DISABLE_IMAGE_RECOVERY")
    monkeypatch.setattr(main.image_recovery, "recover_image_links", lambda *a, **k: 1 / 0)
    main._recover_image_links_on_startup()  # swallowed
