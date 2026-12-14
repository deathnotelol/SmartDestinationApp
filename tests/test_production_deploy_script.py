from pathlib import Path
import subprocess


def test_production_deploy_script_has_valid_shell_syntax():
    script = Path("scripts/deploy_production.sh")
    result = subprocess.run(
        ["bash", "-n", str(script)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_production_deploy_uses_separate_persistent_paths():
    content = Path("scripts/deploy_production.sh").read_text(encoding="utf-8")
    assert 'DB_DIR="$STATE_ROOT/database"' in content
    assert 'DB_PATH="$DB_DIR/travel_project.db"' in content
    assert 'IMAGE_DIR="$STATE_ROOT/images"' in content
    assert 'MANIFEST_PATH="$STATE_DIR/destination_images.csv"' in content
    assert "fetch --filter=blob:none" in content
    assert "worktree add --detach --no-checkout" in content
    assert "sparse-checkout set --no-cone" in content
    assert 'checkout --detach "$COMMIT"' in content
    assert "'!/data/images/'" in content
    assert "'!/database/travel_project.db'" in content
    assert "'!/data/supporting/destination_images.csv'" in content
    assert "systemctl restart" in content
    assert "command -v rsync" not in content
    assert content.index('systemctl stop "$SERVICE"') < content.index("src.backup(dst)")
    assert "/usr/local/bin/smartdestination-deploy" in content
    assert 'export DB_PATH="$PREFLIGHT_DB"' in content
    assert 'PREFLIGHT_DB="$DB_PATH"' in content
    assert 'export SMARTDESTINATION_IMAGE_DIR="$IMAGE_DIR"' in content
    assert '"SMARTDESTINATION_LEGACY_IMAGE_DIR": "/var/www/smartdestinationapp/data/images"' in content
    assert 'export SMARTDESTINATION_IMAGE_MANIFEST="$PREFLIGHT_MANIFEST"' in content
    assert 'PREFLIGHT_MANIFEST="$MANIFEST_PATH"' in content
