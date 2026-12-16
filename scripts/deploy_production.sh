#!/usr/bin/env bash
# Safe, repeatable deployment for the self-hosted SmartDestinationApp API.
# Run as the moha deploy user. Production data lives outside every Git release.
set -Eeuo pipefail

APP_ROOT="/var/www/smartdestinationapp"
RELEASES_ROOT="/var/www/smartdestinationapp-releases"
CURRENT_LINK="/var/www/smartdestinationapp-current"
FRONTEND_CURRENT_LINK="/var/www/smartdestinationapp-frontend-current"
APACHE_VHOST="/etc/apache2/sites-enabled/app.moha.gov.mm-ssl.conf"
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
SOURCE_DB="$APP_ROOT/database/travel_project.db"
SOURCE_MANIFEST="$APP_ROOT/data/supporting/destination_images.csv"
SERVICE_STOPPED=0

log() { printf '\n[%s] %s\n' "$(date '+%F %T')" "$*"; }
die() { echo "ERROR: $*" >&2; exit 1; }
restart_service_on_error() {
  local status=$?
  if [[ "$status" -ne 0 && "$SERVICE_STOPPED" -eq 1 ]]; then
    echo "Deployment stopped unexpectedly; starting the existing app service." >&2
    sudo systemctl start "$SERVICE" || true
  fi
}
trap restart_service_on_error EXIT

[[ "$DEPLOY_USER" != "root" ]] || die "Run this script as the moha deploy user, not root."
[[ -d "$APP_ROOT/.git" || -f "$APP_ROOT/.git" ]] || die "Git checkout not found at $APP_ROOT"
[[ -x "$PYTHON" ]] || die "Python environment not found: $PYTHON"
[[ -f "$ENV_FILE" ]] || die "Environment file missing: $ENV_FILE"
command -v sudo >/dev/null || die "sudo is required for the systemd switch."
command -v curl >/dev/null || die "curl is required for the health check."
command -v node >/dev/null || die "Node.js is required to build the production frontend."
command -v npm >/dev/null || die "npm is required to build the production frontend."
NODE_MAJOR="$(node -p 'Number(process.versions.node.split(".")[0])')"
[[ "$NODE_MAJOR" -ge 20 ]] || die "Node.js 20 or newer is required (found $(node --version))."
command -v apache2ctl >/dev/null || die "apache2ctl is required to validate the production virtual host."
command -v cp >/dev/null || die "cp is required for persistent image migration."
sudo -v

log "Preparing persistent production directories"
sudo install -d -o "$DEPLOY_USER" -g "$DEPLOY_GROUP" "$RELEASES_ROOT" "$DB_DIR" "$IMAGE_DIR" "$STATE_DIR"

# Detect whether this is the one-time DB move. Do not overwrite a DB already
# configured as persistent, and refuse an unexpected custom DB_PATH.
CURRENT_DB_PATH="$("$PYTHON" - "$ENV_FILE" <<'PY'
import sys
path = sys.argv[1]
value = ""
with open(path, encoding="utf-8") as handle:
    for line in handle:
        item = line.strip()
        if not item or item.startswith("#") or "=" not in item:
            continue
        key, raw = item.split("=", 1)
        if key.strip() == "DB_PATH":
            value = raw.strip().strip('"').strip("'")
            break
print(value)
PY
)"

if [[ -z "$CURRENT_DB_PATH" ]]; then
  FIRST_MIGRATION=1
  PREFLIGHT_DB="$SOURCE_DB"
  PREFLIGHT_MANIFEST="$SOURCE_MANIFEST"
  [[ -s "$SOURCE_DB" ]] || die "Current production database is missing: $SOURCE_DB"
  [[ -s "$SOURCE_MANIFEST" ]] || die "Current server image manifest is missing: $SOURCE_MANIFEST"
elif [[ "$CURRENT_DB_PATH" == "$DB_PATH" ]]; then
  FIRST_MIGRATION=0
  PREFLIGHT_DB="$DB_PATH"
  PREFLIGHT_MANIFEST="$MANIFEST_PATH"
  [[ -s "$DB_PATH" ]] || die "DB_PATH points to persistent storage, but that database is missing."
  [[ -s "$MANIFEST_PATH" ]] || die "Persistent image manifest is missing."
elif [[ "$CURRENT_DB_PATH" == "$APP_ROOT/database/travel_project.db" && -s "$CURRENT_DB_PATH" ]]; then
  # Existing installations may already keep the live DB under APP_ROOT,
  # outside all immutable release worktrees. Preserve that exact DB in place;
  # never copy, move, replace, or reset it during code-only deployments.
  FIRST_MIGRATION=0
  DB_PATH="$CURRENT_DB_PATH"
  DB_DIR="$(dirname "$DB_PATH")"
  sudo install -d -o "$DEPLOY_USER" -g "$DEPLOY_GROUP" "$DB_DIR"
  PREFLIGHT_DB="$DB_PATH"
  PREFLIGHT_MANIFEST="$MANIFEST_PATH"
  [[ -s "$DB_PATH" ]] || die "Existing DB_PATH file is missing."
  [[ -s "$MANIFEST_PATH" ]] || die "Persistent image manifest is missing."
else
  die "DB_PATH already points to an unsupported location. Refusing to migrate or overwrite it."
fi

log "Fetching application code only from origin/$BRANCH"
git -C "$APP_ROOT" fetch --filter=blob:none --prune origin "$BRANCH"
COMMIT="$(git -C "$APP_ROOT" rev-parse "origin/$BRANCH")"
SHORT="${COMMIT:0:12}"
RELEASE_DIR="$RELEASES_ROOT/$SHORT"

if [[ ! -d "$RELEASE_DIR" ]]; then
  # --no-checkout plus blob filtering prevents production image and DB blobs
  # from being downloaded/materialised from GitHub.
  git -C "$APP_ROOT" worktree add --detach --no-checkout "$RELEASE_DIR" "$COMMIT"
elif ! git -C "$APP_ROOT" worktree list --porcelain | grep -Fq "worktree $RELEASE_DIR"; then
  die "Release path exists but is not a registered Git worktree: $RELEASE_DIR"
fi

git -C "$RELEASE_DIR" sparse-checkout init --no-cone
git -C "$RELEASE_DIR" sparse-checkout set --no-cone '/*' '!/data/images/' '!/database/travel_project.db' '!/data/supporting/destination_images.csv'
git -C "$RELEASE_DIR" checkout --detach "$COMMIT"

# Assert that production state was excluded before continuing.
[[ ! -e "$RELEASE_DIR/database/travel_project.db" ]] || die "Seed database unexpectedly present in release checkout."
[[ ! -e "$RELEASE_DIR/data/supporting/destination_images.csv" ]] || die "Image manifest unexpectedly present in release checkout."
if [[ -d "$RELEASE_DIR/data/images" ]] && find "$RELEASE_DIR/data/images" -type f -print -quit | grep -q .; then
  die "Image files unexpectedly present in release checkout."
fi

# Build the React/Vite frontend inside this immutable release.
[[ -f "$RELEASE_DIR/frontend/package.json" ]] || die "Frontend package.json is missing."
[[ -f "$RELEASE_DIR/frontend/package-lock.json" ]] || die "Frontend package-lock.json is missing."
log "Preparing the latest Android APK for the official download URL"
APK_RELEASE_JSON="$STATE_DIR/latest-android-release.json"
APK_DOWNLOAD_URL=""
if curl --fail --silent --show-error --location --retry 5 --retry-all-errors --retry-delay 4 --connect-timeout 15 --max-time 90 \
  "https://api.github.com/repos/deathnotelol/SmartDestinationApp/releases/latest" \
  -o "$APK_RELEASE_JSON"; then
  APK_DOWNLOAD_URL="$("$PYTHON" - "$APK_RELEASE_JSON" "$COMMIT" <<'PY'
import json, sys
path, commit = sys.argv[1:3]
with open(path, encoding="utf-8") as handle:
    release = json.load(handle)
body = release.get("body") or ""
if f"Commit: {commit}" not in body:
    raise SystemExit("Latest Android Release does not match this deployment commit. Wait for the Android release workflow to finish, then run smartdestination-deploy again.")
asset = next((item for item in release.get("assets", []) if item.get("name") == "smartdestination-android.apk"), None)
if not asset or asset.get("state") != "uploaded":
    raise SystemExit("Latest Android Release is missing the published APK asset.")
print(asset["browser_download_url"])
PY
)"
else
  log "GitHub API unavailable; resolving the latest release through github.com instead"
  RELEASE_PAGE_URL="https://github.com/deathnotelol/SmartDestinationApp/releases/latest"
  RELEASE_FINAL_URL="$(curl --fail --silent --show-error --location --retry 4 --retry-all-errors --retry-delay 4 --connect-timeout 15 --max-time 120 -o "$STATE_DIR/latest-android-release.html" -w '%{url_effective}' "$RELEASE_PAGE_URL")"
  "$PYTHON" - "$STATE_DIR/latest-android-release.html" "$RELEASE_FINAL_URL" "$COMMIT" <<'PY'
import re, sys
from html import unescape
from urllib.parse import urlparse
page_path, final_url, commit = sys.argv[1:4]
tag = urlparse(final_url).path.rstrip("/").split("/")[-1]
if not tag or tag == "latest":
    raise SystemExit("Could not resolve the latest Android Release tag from github.com.")
with open(page_path, encoding="utf-8") as handle:
    page = unescape(handle.read())
if f"Commit: {commit}" not in page:
    raise SystemExit("Latest Android Release page does not confirm the deployment commit. Refusing to publish an unverified APK.")
if "smartdestination-android.apk" not in page:
    raise SystemExit("Latest Android Release page does not list the APK asset.")
print(f"Verified latest release tag: {tag}")
PY
  RELEASE_TAG="$(printf '%s' "$RELEASE_FINAL_URL" | sed 's#.*/##')"
  APK_DOWNLOAD_URL="https://github.com/deathnotelol/SmartDestinationApp/releases/download/$RELEASE_TAG/smartdestination-android.apk"
fi
mkdir -p "$RELEASE_DIR/frontend/public/downloads"
APK_TMP="$RELEASE_DIR/frontend/public/downloads/smartdestination-android.apk.tmp"
curl --fail --show-error --location --retry 3 --retry-delay 3 "$APK_DOWNLOAD_URL" -o "$APK_TMP"
"$PYTHON" - "$APK_TMP" <<'PY'
import sys, zipfile
path = sys.argv[1]
with zipfile.ZipFile(path) as apk:
    if "AndroidManifest.xml" not in apk.namelist():
        raise SystemExit("Downloaded file is not a valid Android APK (AndroidManifest.xml missing).")
print(f"Verified Android APK archive: {path}")
PY
mv -f "$APK_TMP" "$RELEASE_DIR/frontend/public/downloads/smartdestination-android.apk"

log "Installing locked frontend dependencies and building the production UI"
(
  cd "$RELEASE_DIR/frontend"
  npm ci --no-audit --no-fund
  npm run build
)
[[ -s "$RELEASE_DIR/frontend/dist/index.html" ]] || die "Frontend build did not produce frontend/dist/index.html."
[[ -d "$RELEASE_DIR/frontend/dist/assets" ]] || die "Frontend build did not produce frontend/dist/assets."

# Reuse the existing venv. Install dependencies only when requirements change.
if [[ ! -e "$RELEASE_DIR/.venv" ]]; then
  ln -s "$APP_ROOT/.venv" "$RELEASE_DIR/.venv"
fi
[[ -x "$RELEASE_DIR/.venv/bin/python" ]] || die "Release Python environment is invalid."
REQ_HASH="$(sha256sum "$RELEASE_DIR/backend/requirements.txt" | awk '{print $1}')"
OLD_REQ_HASH="$(cat "$STATE_DIR/backend-requirements.sha256" 2>/dev/null || true)"
NEEDS_DEPS=0
if [[ "$REQ_HASH" != "$OLD_REQ_HASH" ]]; then
  NEEDS_DEPS=1
fi

# Preflight against the currently live DB/manifest on the first run. No
# production data is copied while the running API can still write to it.
run_preflight() {
  export DB_PATH="$PREFLIGHT_DB"
  export SMARTDESTINATION_IMAGE_DIR="$IMAGE_DIR"
  export SMARTDESTINATION_IMAGE_MANIFEST="$PREFLIGHT_MANIFEST"
  (
    cd "$RELEASE_DIR"
    "$RELEASE_DIR/.venv/bin/python" -m compileall -q backend src
    "$RELEASE_DIR/.venv/bin/python" - <<'PY'
import os, sqlite3
from pathlib import Path
from src.database import DB_PATH, IMAGES_DIR, IMAGE_MANIFEST_PATH
assert DB_PATH == os.environ["DB_PATH"], (DB_PATH, os.environ["DB_PATH"])
assert IMAGES_DIR == os.environ["SMARTDESTINATION_IMAGE_DIR"]
assert IMAGE_MANIFEST_PATH == os.environ["SMARTDESTINATION_IMAGE_MANIFEST"]
assert Path(DB_PATH).is_file(), "Production database is missing"
assert Path(IMAGES_DIR).is_dir(), "Persistent image directory is missing"
assert Path(IMAGE_MANIFEST_PATH).is_file(), "Production image manifest is missing"
conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
try:
    integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    count = conn.execute("SELECT COUNT(*) FROM destinations").fetchone()[0]
finally:
    conn.close()
assert integrity == "ok", f"Database integrity check failed: {integrity}"
assert count > 0, "Production catalogue is empty"
print(f"Preflight OK: {count} destination rows; SQLite integrity_check=ok")
PY
  )
}
log "Running release preflight against current production data"
run_preflight

# A short first-run maintenance window prevents losing writes between the
# SQLite snapshot and the DB_PATH switch. Future code-only releases skip this.
if [[ "$FIRST_MIGRATION" -eq 1 || "$NEEDS_DEPS" -eq 1 ]]; then
  log "Stopping only $SERVICE for the one-time data move / dependency update"
  sudo systemctl stop "$SERVICE"
  SERVICE_STOPPED=1
fi

if [[ "$NEEDS_DEPS" -eq 1 ]]; then
  log "Backend requirements changed; installing dependencies while the API is stopped"
  "$RELEASE_DIR/.venv/bin/python" -m pip install -r "$RELEASE_DIR/backend/requirements.txt"
  printf '%s\n' "$REQ_HASH" > "$STATE_DIR/backend-requirements.sha256"
fi

if [[ "$FIRST_MIGRATION" -eq 1 ]]; then
  log "Moving the latest stopped-service SQLite state to persistent storage (one-time)"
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
        integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
        count = dst.execute("SELECT COUNT(*) FROM destinations").fetchone()[0]
        if integrity != "ok" or count <= 0:
            raise SystemExit(f"Refusing invalid/empty DB migration: integrity={integrity}, destinations={count}")
        print(f"Persistent DB ready: {count} destination rows; integrity_check=ok")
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
  # Capture the final server manifest only after API writes have stopped.
  install -m 0640 "$SOURCE_MANIFEST" "$MANIFEST_PATH"
  # Keep any existing persistent images; copy only missing server-local files.
  if [[ -d "$APP_ROOT/data/images" ]]; then
    cp -an "$APP_ROOT/data/images/." "$IMAGE_DIR/"
  fi
fi

log "Setting persistent paths in .env (all other settings/secrets are preserved)"
"$PYTHON" - "$ENV_FILE" "$DB_PATH" "$IMAGE_DIR" "$MANIFEST_PATH" <<'PY'
import os, stat, sys, tempfile
path, db, images, manifest = sys.argv[1:5]
updates = {
    "DB_PATH": db,
    "SMARTDESTINATION_IMAGE_DIR": images,
    "SMARTDESTINATION_IMAGE_MANIFEST": manifest,
    "SMARTDESTINATION_LEGACY_IMAGE_DIR": "/var/www/smartdestinationapp/data/images",
}
st = os.stat(path)
with open(path, encoding="utf-8") as f:
    lines = f.read().splitlines()
seen, out = set(), []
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

# Switch preflight to the final persistent paths and verify the migrated copy.
PREFLIGHT_DB="$DB_PATH"
PREFLIGHT_MANIFEST="$MANIFEST_PATH"
run_preflight

OLD_TARGET=""
if [[ -L "$CURRENT_LINK" ]]; then
  OLD_TARGET="$(readlink -f "$CURRENT_LINK")"
fi

# Keep the old Apache build as a rollback target on the first full-stack run.
if [[ ! -e "$FRONTEND_CURRENT_LINK" && ! -L "$FRONTEND_CURRENT_LINK" ]]; then
  [[ -s "$APP_ROOT/frontend/dist/index.html" ]] || die "Existing Apache frontend is missing."
  sudo ln -s "$APP_ROOT/frontend/dist" "$FRONTEND_CURRENT_LINK"
fi
OLD_FRONTEND_TARGET="$(readlink -f "$FRONTEND_CURRENT_LINK" 2>/dev/null || true)"
[[ -d "$OLD_FRONTEND_TARGET" ]] || die "Current frontend target is missing."
FRONTEND_NEXT_LINK="$FRONTEND_CURRENT_LINK.next"
sudo rm -f "$FRONTEND_NEXT_LINK"
sudo ln -s "$RELEASE_DIR/frontend/dist" "$FRONTEND_NEXT_LINK"
sudo mv -Tf "$FRONTEND_NEXT_LINK" "$FRONTEND_CURRENT_LINK"

# Point Apache at the stable frontend symlink. The symlink target changes on
# every deployment, so the same vhost serves each release without Vercel.
[[ -f "$APACHE_VHOST" ]] || die "Apache HTTPS virtual host not found: $APACHE_VHOST"
APACHE_CONFIG_REAL="$(sudo readlink -f "$APACHE_VHOST")"
[[ -f "$APACHE_CONFIG_REAL" ]] || die "Apache virtual host target is missing."
APACHE_BACKUP="$STATE_DIR/app.moha.gov.mm-ssl.conf.pre-frontend-deploy"
if ! sudo test -f "$APACHE_BACKUP"; then sudo cp -a "$APACHE_CONFIG_REAL" "$APACHE_BACKUP"; fi
sudo python3 - "$APACHE_CONFIG_REAL" "$APP_ROOT/frontend/dist" "$FRONTEND_CURRENT_LINK" <<'PY'
import os, stat, sys, tempfile
path, old, new = sys.argv[1:4]
with open(path, encoding="utf-8") as handle:
    content = handle.read()
if new not in content:
    if old not in content:
        raise SystemExit(f"Expected Apache frontend path not found: {old}")
    content = content.replace(old, new)
if f"DocumentRoot {new}" not in content or f"<Directory {new}>" not in content:
    raise SystemExit("Apache DocumentRoot/Directory do not point to the stable frontend path.")
st = os.stat(path)
fd, tmp = tempfile.mkstemp(prefix=".apache-vhost.", dir=os.path.dirname(path), text=True)
try:
    with os.fdopen(fd, "w", encoding="utf-8") as handle: handle.write(content)
    os.chmod(tmp, stat.S_IMODE(st.st_mode))
    os.chown(tmp, st.st_uid, st.st_gid)
    os.replace(tmp, path)
except Exception:
    try: os.unlink(tmp)
    except FileNotFoundError: pass
    raise
PY
if ! sudo apache2ctl configtest; then
  sudo ln -sfn "$OLD_FRONTEND_TARGET" "$FRONTEND_NEXT_LINK"
  sudo mv -Tf "$FRONTEND_NEXT_LINK" "$FRONTEND_CURRENT_LINK"
  die "Apache config validation failed; frontend pointer rolled back."
fi

NEXT_LINK="$CURRENT_LINK.next"
sudo rm -f "$NEXT_LINK"
sudo ln -s "$RELEASE_DIR" "$NEXT_LINK"
sudo mv -Tf "$NEXT_LINK" "$CURRENT_LINK"

# Install a single stable systemd configuration. The release pointer already
# exists before the first-time WorkingDirectory override is activated.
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
  if [[ -n "$OLD_FRONTEND_TARGET" ]]; then
    sudo ln -sfn "$OLD_FRONTEND_TARGET" "$FRONTEND_NEXT_LINK"
    sudo mv -Tf "$FRONTEND_NEXT_LINK" "$FRONTEND_CURRENT_LINK"
  fi
  sudo systemctl restart "$SERVICE" || true
  sudo systemctl reload apache2 || true
  die "Service restart failed; rollback attempted."
fi
SERVICE_STOPPED=0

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
  if [[ -n "$OLD_FRONTEND_TARGET" ]]; then
    sudo ln -sfn "$OLD_FRONTEND_TARGET" "$FRONTEND_NEXT_LINK"
    sudo mv -Tf "$FRONTEND_NEXT_LINK" "$FRONTEND_CURRENT_LINK"
  fi
  sudo systemctl reload apache2 || true
  die "Health check failed; rollback attempted. See journalctl -u $SERVICE."
fi

log "Reloading Apache for the new frontend"
if ! sudo systemctl reload apache2; then
  if [[ -n "$OLD_TARGET" ]]; then
    sudo ln -sfn "$OLD_TARGET" "$NEXT_LINK"
    sudo mv -Tf "$NEXT_LINK" "$CURRENT_LINK"
    sudo systemctl restart "$SERVICE" || true
  fi
  if [[ -n "$OLD_FRONTEND_TARGET" ]]; then
    sudo ln -sfn "$OLD_FRONTEND_TARGET" "$FRONTEND_NEXT_LINK"
    sudo mv -Tf "$FRONTEND_NEXT_LINK" "$FRONTEND_CURRENT_LINK"
  fi
  sudo systemctl reload apache2 || true
  die "Apache reload failed; rollback attempted."
fi

log "Checking the live HTTPS frontend"
if ! curl --silent --show-error --fail --insecure --resolve app.moha.gov.mm:443:127.0.0.1 https://app.moha.gov.mm/ -o "$STATE_DIR/last-frontend.html"; then
  if [[ -n "$OLD_TARGET" ]]; then
    sudo ln -sfn "$OLD_TARGET" "$NEXT_LINK"
    sudo mv -Tf "$NEXT_LINK" "$CURRENT_LINK"
    sudo systemctl restart "$SERVICE" || true
  fi
  if [[ -n "$OLD_FRONTEND_TARGET" ]]; then
    sudo ln -sfn "$OLD_FRONTEND_TARGET" "$FRONTEND_NEXT_LINK"
    sudo mv -Tf "$FRONTEND_NEXT_LINK" "$FRONTEND_CURRENT_LINK"
  fi
  sudo systemctl reload apache2 || true
  die "Frontend HTTPS smoke check failed; rollback attempted."
fi
grep -q '<div id="root"' "$STATE_DIR/last-frontend.html" || die "Frontend HTML is missing the React root element."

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
printf '\nFrontend: %s\nPersistent DB: %s\nPersistent images: %s\nPersistent manifest: %s\n' "$FRONTEND_CURRENT_LINK" "$DB_PATH" "$IMAGE_DIR" "$MANIFEST_PATH"
