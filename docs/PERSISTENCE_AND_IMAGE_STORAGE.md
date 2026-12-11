# Database persistence and image storage

## Database on a Railway Volume

The SQLite file is committed as `database/travel_project.db` (the seed). Railway's
container filesystem is ephemeral, so every deploy resets it. To keep live data
(accounts, admin edits, interaction events):

1. In the Railway service, add a Volume mounted at `/data`.
2. Set the service variable `DB_PATH=/data/travel_project.db`.
3. Redeploy. On first start the backend copies the committed seed to
   `/data/travel_project.db` (SQLite backup API, atomic, never overwrites).
   Later starts use the existing file untouched.

Do not mount the volume at `/app/database`: it would hide the committed seed.

### Migrating existing live data (do this BEFORE the first deploy with the volume)
1. Sign in as an admin and download `GET /api/admin/backup` (header `X-Admin-Token`);
   keep the file private.
2. Verify it: `sqlite3 file.db "PRAGMA integrity_check; SELECT COUNT(*) FROM destinations;"`.
3. Attach the volume, set `DB_PATH`, deploy (database is seeded from git).
4. To restore the live data, stop writes, copy the backup over `/data/travel_project.db`
   (for example with `railway ssh`), restart, and check `/api/health`.

### Backup endpoint
`GET /api/admin/backup` requires an admin or superadmin session. It writes an
integrity-checked snapshot with SQLite's online backup API to a temp file,
streams it as `travel_project_<UTC timestamp>.db` with `Cache-Control: no-store`,
then deletes the temp file. The snapshot contains password hashes; treat it as
secret. Nothing is logged except normal access lines.

## Images: GitHub is the permanent store

* Admin uploads are validated, auto-rotated, stripped of metadata, resized to at
  most 1600 px and saved as JPEG (quality 82), then committed to
  `data/images/uploads/<sha256-prefix>.jpg`. Identical content is never committed twice.
* All files of one request go into a single commit (git data API); GitHub rate
  limits (`Retry-After`, `X-RateLimit-*`) are honoured with bounded retries.
* SQLite stores only the `https://raw.githubusercontent.com/...` URL.
  `data/supporting/destination_images.csv` is updated (one commit, only when the
  row changes) whenever a destination with such URLs is saved.
* If `GITHUB_REPOSITORY`, `GITHUB_TOKEN`, or a dedicated non-deployment
  `GITHUB_IMAGE_BRANCH` is missing, the upload endpoint returns 503 instead of
  using the ephemeral disk (set `ALLOW_LOCAL_IMAGE_UPLOADS=1` for local dev only).
* The token lives only in backend environment variables.

### Avoiding redeploys on image commits
Railway deploys every push to the branch it tracks (`main`), so each upload used to
redeploy the backend. Set `GITHUB_IMAGE_BRANCH=image-storage` on the backend: uploads and
manifest syncs then go to that dedicated branch and no deployment is triggered.
The repository's `image-storage` branch is prepared separately. Uploads fail closed
if this variable is missing or points to the Railway deployment branch; the code
never silently falls back to `main`. Raw URLs include the branch name, so keep the branch.
Periodically open a PR `image-storage` -> `main` if you want the images and manifest in
`main`; merging it deploys once, on purpose.

As a second guard, set Watch Paths on the Railway service so changes under
`data/images/**` do not trigger deploys.

## Model-rebuild workflow fix (manual GitHub edit required)

`.github/workflows/retrain-destination-model.yml` as it exists on `main` retrains on
every branch push that touches `src/database.py`, can push to `main` from any
branch, and commits `database/travel_project.db`. The corrected version is in
`docs/workflow-fixes/retrain-destination-model.yml` (patch:
`docs/workflow-fixes/retrain-destination-model.patch`). Railway's GitHub app cannot
push workflow files, so copy it over the live file on GitHub (web editor, or
`git apply docs/workflow-fixes/retrain-destination-model.patch`) and commit it to
`main` **before merging the persistence PR**.

What it changes: a read-only `validate` job runs on PRs and `main` pushes; a separate
`publish` job (write access) runs only for `refs/heads/main` and never for pull
requests, with a second in-script branch check; the production database is never
packaged or committed (it is only used inside the CI runner); `src/database.py` no
longer triggers retraining; the stale-source guard compares the trained commit with
`origin/main`. Consequence: if the dataset CSV changes, refresh the seed database
deliberately in a reviewed PR rather than by the bot.

## Security and recovery settings

| Variable | Purpose |
|---|---|
| `SMARTDESTINATION_ADMIN_PASSWORD` | Bootstrap superadmin password (at least 12 characters, not a default). Without it no admin is created. |
| `SMARTDESTINATION_ADMIN_USERNAME` | Bootstrap admin name (default `admin`). |
| `SMARTDESTINATION_SESSION_SECRET` | Stable session signing key. Without it on Railway, sessions end on every restart. |
| `SMARTDESTINATION_DISABLE_IMAGE_RECOVERY` | `1` turns off the startup image-link recovery. |

- The committed seed database contains an `admin` superadmin whose password is the old default. On startup any admin or superadmin that still uses a known default password is given the bootstrap password (if its username matches) or disabled. Real passwords are never changed.
- `GET /api/admin/backup` is superadmin only and contains password hashes.
- On startup, destinations with an EMPTY `image_path` are re-linked from `data/supporting/destination_images.csv` (plus the same file on `GITHUB_IMAGE_BRANCH`). Rows that already have an image are never changed. Images not listed in the manifest (the orphan files) are never linked automatically. Caveat: an image the admin deliberately cleared is re-filled from the manifest.
- The 75 test accounts and 56 test events that were in the seed were removed (pre-scrub copy kept outside the repo); only the `admin` superadmin remains.
