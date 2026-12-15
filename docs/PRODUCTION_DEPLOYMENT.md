# Production deployment and persistent data

The self-hosted production server uses immutable code releases and a separate
persistent data directory. **Never run `git pull`, `git reset`, or
`git clean` in the live release to deploy.**

## Data ownership

| Item | Production location | Source during deploy |
|---|---|---|
| Application code and backend model artifacts | `/var/www/smartdestinationapp-releases/<commit>` | GitHub `main` |
| Active release pointer | `/var/www/smartdestinationapp-current` | Atomic symlink switch |
| SQLite production database | `/var/lib/smartdestinationapp/database/travel_project.db` | Existing server DB, migrated once |
| Uploaded images | `/var/lib/smartdestinationapp/images` | Existing server image directory |
| Destination image manifest | `/var/lib/smartdestinationapp/state/destination_images.csv` | Existing server manifest, migrated once |
| Legacy image path mapping | `SMARTDESTINATION_LEGACY_IMAGE_DIR=/var/www/smartdestinationapp/data/images` | Maps older absolute DB image paths to the persistent image directory |
| Secrets and runtime configuration | `/var/www/smartdestinationapp/.env` | Existing server file; only persistent path keys are maintained |

The deployment script explicitly sets `DB_PATH`,
`SMARTDESTINATION_IMAGE_DIR`, `SMARTDESTINATION_IMAGE_MANIFEST`, and `SMARTDESTINATION_LEGACY_IMAGE_DIR`.
The application reads these paths (including a compatibility path for older absolute image references) rather than the database, images, or manifest
inside a GitHub checkout. Blob-filtered fetch and sparse checkout exclude the
seed database, image files, and manifest before release files are materialised.

## First deployment and later deployments

Run as the `moha` user. The first run can download only the deployment
script (not the database or images), so it does not require pulling into the
currently dirty production checkout:

```bash
curl -fsSL https://raw.githubusercontent.com/deathnotelol/SmartDestinationApp/main/scripts/deploy_production.sh -o /tmp/deploy_production.sh
bash /tmp/deploy_production.sh
```

After the first successful deployment, the script installs
`/usr/local/bin/smartdestination-deploy`. Every later deployment is one command:

```bash
smartdestination-deploy
```

That command refreshes the deployment script from GitHub and deploys the latest
`main` code without running `git pull` in the dirty production checkout.

The first run performs a one-time migration of the current production SQLite
database using SQLite's online backup API. For that first DB move only, it stops
the API briefly before the final snapshot so no writes can be lost between the
copy and the DB path switch; if setup fails, it attempts to start the existing
service again. It preserves the existing image folder and manifest, writes only
the four persistent path settings to `.env` while preserving all other
secrets/settings and file permissions, installs one systemd drop-in, and deploys
the latest `main` commit.

Later runs use the same command. They fetch code into a new Git worktree,
reuse the existing Python environment, install backend dependencies only if
`backend/requirements.txt` changed, run compile/database/path preflight checks,
and atomically switch the active release. The service health endpoint is checked
after restart; on failure the script attempts to restore the previous release.

Normal deployments do not back up, download, replace, import, or overwrite the
production database, uploaded images, image manifest, or `.env`. Existing
releases are retained for rollback. Each deployment builds the React frontend, switches the frontend release pointer, restarts `smartdestinationapp-api`, reloads Apache, and checks both the API and HTTPS frontend.

## Safety notes

- Do not put the production SQLite database, uploaded images, manifest, or
  secrets in GitHub.
- Do not run `src/import_dataset.py` against the production DB during a
  code-only release.
- The React frontend is built and served directly by Apache on the same Ubuntu server. Vercel and Railway are not part of this production deployment.
- To roll back manually, point `/var/www/smartdestinationapp-current` at a
  previous directory under `/var/www/smartdestinationapp-releases`, then
  restart `smartdestinationapp-api`.
