from pathlib import Path

from src import database


def test_relative_local_images_resolve_from_persistent_directory(tmp_path, monkeypatch):
    image_root = tmp_path / "persistent-images"
    image_root.mkdir()
    (image_root / "photo.jpg").write_bytes(b"image")
    monkeypatch.setattr(database, "IMAGES_DIR", str(image_root))

    assert database._local_image_file_exists("data/images/photo.jpg")


def test_legacy_absolute_image_paths_resolve_from_persistent_directory(tmp_path, monkeypatch):
    image_root = tmp_path / "persistent-images"
    legacy_root = tmp_path / "old-checkout" / "data" / "images"
    image_root.mkdir()
    legacy_root.mkdir(parents=True)
    (image_root / "photo.jpg").write_bytes(b"image")
    monkeypatch.setattr(database, "IMAGES_DIR", str(image_root))
    monkeypatch.setenv("SMARTDESTINATION_LEGACY_IMAGE_DIR", str(legacy_root))

    assert database._local_image_file_exists(str(legacy_root / "photo.jpg"))

def test_json_image_lists_resolve_local_files_from_persistent_directory(tmp_path, monkeypatch):
    import json

    image_root = tmp_path / "persistent-images"
    image_root.mkdir()
    (image_root / "photo.jpg").write_bytes(b"image")
    monkeypatch.setattr(database, "IMAGES_DIR", str(image_root))

    assert database._local_image_file_exists(
        json.dumps(["data/images/photo.jpg"])
    )
