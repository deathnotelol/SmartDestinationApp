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
| Secrets and runtime configuration | `/var/www/smartdestinationapp/.env` | Existing server file; only persistent path keys are maintained |

The deployment script explicitly sets `DB_PATH`,
`SMARTDESTINATION_IMAGE_DIR`, and `SMARTDESTINATION_IMAGE_MANIFEST`.
The application reads these paths rather than the database, images, or manifest
inside a GitHub checkout. The checked-out seed database and manifest are removed
from each release directory as an additional guard.

## First deployment and later deployments

Run as the `moha` user:

```bash
cd /var/www/smartdestinationapp
bash scripts/deploy_production.sh
```

The first run performs a one-time migration of the current production SQLite
database using SQLite's online backup API, preserves the existing image folder
and manifest, writes only the three persistent path settings to `.env` while
preserving all other secrets/settings and file permissions, installs one
systemd drop-in, and deploys the latest `main` commit.

Later runs use the same command. They fetch code into a new Git worktree,
reuse the existing Python environment, install backend dependencies only if
`backend/requirements.txt` changed, run compile/database/path preflight checks,
and atomically switch the active release. The service health endpoint is checked
after restart; on failure the script attempts to restore the previous release.

Normal deployments do not back up, download, replace, import, or overwrite the
production database, uploaded images, image manifest, or `.env`. Existing
releases are retained for rollback. Only the `smartdestinationapp-api` systemd
service is restarted.

## Safety notes

- Do not put the production SQLite database, uploaded images, manifest, or
  secrets in GitHub.
- Do not run `src/import_dataset.py` against the production DB during a
  code-only release.
- The React frontend is deployed separately on Vercel; this script deploys the
  self-hosted FastAPI backend only.
- To roll back manually, point `/var/www/smartdestinationapp-current` at a
  previous directory under `/var/www/smartdestinationapp-releases`, then
  restart `smartdestinationapp-api`.
