from pathlib import Path

from backend.image_recovery import manifest_links


def test_image_recovery_reads_persistent_manifest_and_image_directory(tmp_path, monkeypatch):
    release_root = tmp_path / "release"
    image_root = tmp_path / "persistent" / "images"
    state_root = tmp_path / "persistent" / "state"
    (release_root / "data" / "supporting").mkdir(parents=True)
    image_root.mkdir(parents=True)
    state_root.mkdir(parents=True)
    (image_root / "custom-photo.jpg").write_bytes(b"image")
    manifest = state_root / "destination_images.csv"
    manifest.write_text(
        "destination_id,image_path\nCUSTOM-42,data/images/custom-photo.jpg\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("SMARTDESTINATION_IMAGE_DIR", str(image_root))
    monkeypatch.setenv("SMARTDESTINATION_IMAGE_MANIFEST", str(manifest))

    assert manifest_links(release_root) == {
        "CUSTOM-42": ["data/images/custom-photo.jpg"]
    }
