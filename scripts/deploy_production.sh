#!/usr/bin/env bash
# Safe, repeatable deployment for the self-hosted SmartDestinationApp API.
# Run as the moha deploy user from any directory. Production data lives under
# /var/lib/smartdestinationapp and is never checked out from GitHub.
set -Eeuo pipefail

APP_ROOT="/var/www/smartdestinationapp"
RELEASES_ROOT="/var/www/smartdestinationapp-releases"
CURRENT_LINK="/var/www/smartdestinationapp-current"
STATE_ROOT="/var/lib/smartdestinationapp"
DB_DIR="$STATE_ROOT/database"
DB_PATH="$DB_DIR/travel_project.db"
IMAGE_DIR="$STATE_ROOT/images"
STATE_DIR="$STATE_ROOT/state"
MANIFEST_PATH="$STATE_DIR/destination_images.csv"
ENV_FILE="$APP_ROOT/.env"
SERVICE="smartdestinationapp-api"
BRANCH="${DEPLOY_BRANCH:-main}"
DEPLOY_USER="$(id -un)"
DEPLOY_GROUP="$(id -gn)"
PYTHON="$APP_ROOT/.venv/bin/python"

log() { printf '\n[%s] %s\n' "$(date '+%F %T')" "$*"; }
die() { echo "ERROR: $*" >&2; exit 1; }

[[ "$DEPLOY_USER" != "root" ]] || die "Run this script as the moha deploy user, not root."
[[ -d "$APP_ROOT/.git" || -f "$APP_ROOT/.git" ]] || die "Git checkout not found at $APP_ROOT"
[[ -x "$PYTHON" ]] || die "Python environment not found: $PYTHON"
[[ -f "$ENV_FILE" ]] || die "Environment file missing: $ENV_FILE"
command -v sudo >/dev/null || die "sudo is required for the systemd switch."
command -v curl >/dev/null || die "curl is required for the health check."
command -v rsync >/dev/null || die "rsync is required for the one-time image migration."

log "Preparing persistent production directories"
sudo install -d -o "$DEPLOY_USER" -g "$DEPLOY_GROUP" "$RELEASES_ROOT" "$DB_DIR" "$IMAGE_DIR" "$STATE_DIR"

# One-time migration only. Existing persistent files are never overwritten.
if [[ ! -s "$DB_PATH" ]]; then
  SOURCE_DB="$APP_ROOT/database/travel_project.db"
  [[ -s "$SOURCE_DB" ]] || die "Neither persistent DB nor current production DB exists."
  log "Migrating the current live SQLite database to persistent storage (one-time)"
  "$PYTHON" - "$SOURCE_DB" "$DB_PATH" <<'PY'
import os, sqlite3, sys, tempfile
source, target = sys.argv[1:3]
fd, temp = tempfile.mkstemp(prefix=".travel_project.", suffix=".db", dir=os.path.dirname(target))
os.close(fd)
try:
    src = sqlite3.connect(source)
    dst = sqlite3.connect(temp)
    try:
        src.backup(dst)
        result = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            raise SystemExit(f"Source DB integrity check failed: {result}")
        count = dst.execute("SELECT COUNT(*) FROM destinations").fetchone()[0]
        if count <= 0:
            raise SystemExit("Refusing to migrate an empty destinations table.")
        print(f"Verified migrated database: {count} destination rows; integrity_check=ok")
    finally:
        dst.close()
        src.close()
    os.chmod(temp, 0o600)
    os.replace(temp, target)
except Exception:
    try: os.unlink(temp)
    except FileNotFoundError: pass
    raise
PY
fi

# Preserve the server's existing manifest and uploaded files. Never fetch either
# from GitHub, and never replace an already-persisted copy.
if [[ ! -s "$MANIFEST_PATH" ]]; then
  SOURCE_MANIFEST="$APP_ROOT/data/supporting/destination_images.csv"
  [[ -s "$SOURCE_MANIFEST" ]] || die "Current server image manifest is missing."
  install -m 0640 "$SOURCE_MANIFEST" "$MANIFEST_PATH"
  log "Migrated the current server image manifest once"
fi
if [[ -d "$APP_ROOT/data/images" ]]; then
  cp -an "$APP_ROOT/data/images/." "$IMAGE_DIR/"
fi

log "Setting persistent paths in .env (other settings and secrets are preserved)"
"$PYTHON" - "$ENV_FILE" "$DB_PATH" "$IMAGE_DIR" "$MANIFEST_PATH" <<'PY'
import os, stat, sys, tempfile
path, db, images, manifest = sys.argv[1:5]
updates = {
    "DB_PATH": db,
    "SMARTDESTINATION_IMAGE_DIR": images,
    "SMARTDESTINATION_IMAGE_MANIFEST": manifest,
}
st = os.stat(path)
with open(path, encoding="utf-8") as f:
    lines = f.read().splitlines()
seen = set()
out = []
for line in lines:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in line:
        out.append(line)
        continue
    key = line.split("=", 1)[0].strip()
    if key in updates:
        if key not in seen:
            out.append(f"{key}={updates[key]}")
            seen.add(key)
    else:
        out.append(line)
for key, value in updates.items():
    if key not in seen:
        out.append(f"{key}={value}")
fd, temp = tempfile.mkstemp(prefix=".env.deploy.", dir=os.path.dirname(path), text=True)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.chmod(temp, stat.S_IMODE(st.st_mode))
    try: os.chown(temp, st.st_uid, st.st_gid)
    except PermissionError: pass
    os.replace(temp, path)
except Exception:
    try: os.unlink(temp)
    except FileNotFoundError: pass
    raise
PY

log "Fetching code only from origin/$BRANCH"
git -C "$APP_ROOT" fetch --filter=blob:none --prune origin "$BRANCH"
COMMIT="$(git -C "$APP_ROOT" rev-parse "origin/$BRANCH")"
SHORT="${COMMIT:0:12}"
RELEASE_DIR="$RELEASES_ROOT/$SHORT"

if [[ ! -d "$RELEASE_DIR" ]]; then
  # Start without checkout so tracked production images and the seed DB are
  # never materialised from GitHub on this server.
  git -C "$APP_ROOT" worktree add --detach --no-checkout "$RELEASE_DIR" "$COMMIT"
elif ! git -C "$APP_ROOT" worktree list --porcelain | grep -Fq "worktree $RELEASE_DIR"; then
  die "Release path exists but is not a registered Git worktree: $RELEASE_DIR"
fi

# Include application code/artifacts while explicitly excluding production
# database, uploaded image binaries, and the image manifest from Git checkout.
git -C "$RELEASE_DIR" sparse-checkout init --no-cone
git -C "$RELEASE_DIR" sparse-checkout set --no-cone '/*' '!/data/images/' '!/database/travel_project.db' '!/data/supporting/destination_images.csv'
git -C "$RELEASE_DIR" checkout --detach "$COMMIT"

# Reuse the already-installed virtual environment; no package installation on
# normal code-only deployments. Install only when backend requirements change.
if [[ ! -e "$RELEASE_DIR/.venv" ]]; then
  ln -s "$APP_ROOT/.venv" "$RELEASE_DIR/.venv"
fi
[[ -x "$RELEASE_DIR/.venv/bin/python" ]] || die "Release Python environment is invalid."
REQ_HASH="$(sha256sum "$RELEASE_DIR/backend/requirements.txt" | awk '{print $1}')"
OLD_REQ_HASH="$(cat "$STATE_DIR/backend-requirements.sha256" 2>/dev/null || true)"
if [[ "$REQ_HASH" != "$OLD_REQ_HASH" ]]; then
  log "Backend requirements changed; installing dependencies once for this requirements version"
  "$RELEASE_DIR/.venv/bin/python" -m pip install -r "$RELEASE_DIR/backend/requirements.txt"
  printf '%s\n' "$REQ_HASH" > "$STATE_DIR/backend-requirements.sha256"
fi

# Remove the repository's seed DB and checked-in manifest from the release
# checkout. The app is explicitly configured to use the persistent copies.
rm -f "$RELEASE_DIR/database/travel_project.db"
rm -f "$RELEASE_DIR/data/supporting/destination_images.csv"

export DB_PATH="$DB_PATH"
export SMARTDESTINATION_IMAGE_DIR="$IMAGE_DIR"
export SMARTDESTINATION_IMAGE_MANIFEST="$MANIFEST_PATH"
log "Running release preflight"
(
  cd "$RELEASE_DIR"
  "$RELEASE_DIR/.venv/bin/python" -m compileall -q backend src
  "$RELEASE_DIR/.venv/bin/python" - <<'PY'
import os
from pathlib import Path
import sqlite3
from src.database import DB_PATH, IMAGES_DIR, IMAGE_MANIFEST_PATH
expected_db = os.environ["DB_PATH"]
expected_images = os.environ["SMARTDESTINATION_IMAGE_DIR"]
expected_manifest = os.environ["SMARTDESTINATION_IMAGE_MANIFEST"]
assert DB_PATH == expected_db, (DB_PATH, expected_db)
assert IMAGES_DIR == expected_images, (IMAGES_DIR, expected_images)
assert IMAGE_MANIFEST_PATH == expected_manifest, (IMAGE_MANIFEST_PATH, expected_manifest)
assert Path(DB_PATH).is_file(), "Persistent production database is missing"
assert Path(IMAGES_DIR).is_dir(), "Persistent image directory is missing"
assert Path(IMAGE_MANIFEST_PATH).is_file(), "Persistent image manifest is missing"
conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
try:
    count = conn.execute("SELECT COUNT(*) FROM destinations").fetchone()[0]
finally:
    conn.close()
assert count > 0, "Production catalogue is empty"
print(f"Preflight OK: {count} destination rows; DB/images/manifest all resolve outside release code")
PY
)

# Install a single stable systemd configuration. Only this app service is touched.
OVERRIDE_DIR="/etc/systemd/system/$SERVICE.service.d"
OVERRIDE_FILE="$OVERRIDE_DIR/production-release.conf"
if ! sudo test -f "$OVERRIDE_FILE"; then
  log "Installing the one-time systemd release switch configuration"
  sudo install -d "$OVERRIDE_DIR"
  sudo tee "$OVERRIDE_FILE" >/dev/null <<'UNIT'
[Service]
WorkingDirectory=/var/www/smartdestinationapp-current
ExecStart=
ExecStart=/var/www/smartdestinationapp-current/.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8100
UNIT
  sudo systemctl daemon-reload
fi

OLD_TARGET=""
if [[ -L "$CURRENT_LINK" ]]; then
  OLD_TARGET="$(readlink -f "$CURRENT_LINK")"
fi
NEXT_LINK="$CURRENT_LINK.next"
sudo rm -f "$NEXT_LINK"
sudo ln -s "$RELEASE_DIR" "$NEXT_LINK"
sudo mv -Tf "$NEXT_LINK" "$CURRENT_LINK"

log "Restarting only $SERVICE on release $SHORT"
if ! sudo systemctl restart "$SERVICE"; then
  log "Restart failed; rolling back the release pointer"
  if [[ -n "$OLD_TARGET" ]]; then
    sudo ln -sfn "$OLD_TARGET" "$NEXT_LINK"
    sudo mv -Tf "$NEXT_LINK" "$CURRENT_LINK"
  else
    sudo rm -f "$CURRENT_LINK"
    sudo rm -f "$OVERRIDE_FILE"
    sudo systemctl daemon-reload
  fi
  sudo systemctl restart "$SERVICE" || true
  die "Service restart failed; rollback attempted."
fi

HEALTH_URL="http://127.0.0.1:8100/api/health"
HEALTH_OK=0
for attempt in $(seq 1 20); do
  if curl --silent --show-error --fail "$HEALTH_URL" -o "$STATE_DIR/last-health.json"; then
    if grep -q '"status"[[:space:]]*:[[:space:]]*"ok"' "$STATE_DIR/last-health.json"; then
      HEALTH_OK=1
      break
    fi
  fi
  sleep 2
done
if [[ "$HEALTH_OK" -ne 1 ]]; then
  log "Health check failed; rolling back the release pointer"
  if [[ -n "$OLD_TARGET" ]]; then
    sudo ln -sfn "$OLD_TARGET" "$NEXT_LINK"
    sudo mv -Tf "$NEXT_LINK" "$CURRENT_LINK"
    sudo systemctl restart "$SERVICE" || true
  else
    sudo rm -f "$CURRENT_LINK"
    sudo rm -f "$OVERRIDE_FILE"
    sudo systemctl daemon-reload
    sudo systemctl restart "$SERVICE" || true
  fi
  die "Health check failed; rollback attempted. See journalctl -u $SERVICE."
fi

log "Installing the reusable smartdestination-deploy command"
sudo tee /usr/local/bin/smartdestination-deploy >/dev/null <<'WRAPPER'
#!/usr/bin/env bash
set -Eeuo pipefail
STATE_DIR="/var/lib/smartdestinationapp/state"
SCRIPT_PATH="$STATE_DIR/deploy_production.sh"
TMP_PATH="$SCRIPT_PATH.tmp"
BRANCH="${DEPLOY_BRANCH:-main}"
curl --fail --silent --show-error --location \
  "https://raw.githubusercontent.com/deathnotelol/SmartDestinationApp/${BRANCH}/scripts/deploy_production.sh" \
  -o "$TMP_PATH"
chmod 0750 "$TMP_PATH"
mv -f "$TMP_PATH" "$SCRIPT_PATH"
exec bash "$SCRIPT_PATH"
WRAPPER
sudo chmod 0755 /usr/local/bin/smartdestination-deploy

log "Deployment successful"
printf 'Release: %s\n' "$COMMIT"
printf 'Health:  '
cat "$STATE_DIR/last-health.json"
printf '\nPersistent DB: %s\nPersistent images: %s\nPersistent manifest: %s\n' "$DB_PATH" "$IMAGE_DIR" "$MANIFEST_PATH"
