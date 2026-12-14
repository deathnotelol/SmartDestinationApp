# Self-hosted production deployment

## Deployment flow

A push or merge to `main` runs `.github/workflows/deploy-self-hosted.yml`.
The workflow connects to the MOHA Ubuntu server over SSH, fast-forwards the
checkout, builds the React frontend, restarts the FastAPI systemd service, and
checks the local API health endpoint.

Image uploads are stored on the server's persistent disk and are not committed
to GitHub, so uploading a photo does not trigger a deployment.

## Required GitHub Actions repository secrets

Configure these under **Settings → Secrets and variables → Actions → New repository secret**:

| Secret | Value |
|---|---|
| `DEPLOY_HOST` | Public IP or DNS name of the MOHA server |
| `DEPLOY_USER` | `moha` |
| `DEPLOY_PORT` | `7510` (current SSH port) |
| `DEPLOY_SSH_KEY` | Private key for a dedicated deploy key installed in `moha`'s `authorized_keys` |
| `DEPLOY_KNOWN_HOSTS` | Pinned SSH host-key line for this host and port |

The matching public key must be installed for the `moha` account. Before
enabling the workflow, provision the persistent directory once from an
administrator shell:

```bash
sudo install -d -o moha -g moha -m 0750 /var/lib/smartdestinationapp
sudo install -d -o moha -g moha -m 0750 /var/lib/smartdestinationapp/images
```

Allow the deploy user to restart only this application service without an
interactive password. Confirm the executable path with `command -v systemctl`,
then create a sudoers rule using `visudo` (adjust the path if necessary):

```bash
sudo visudo -f /etc/sudoers.d/smartdestination-deploy
```

Add this single rule:

```text
moha ALL=(root) NOPASSWD: /usr/bin/systemctl restart smartdestinationapp-api
```

Validate it with `sudo visudo -cf /etc/sudoers.d/smartdestination-deploy`.
Keep private keys and host-key material out of the repository.

## Persistent data

Before the first deployment, create `/var/lib/smartdestinationapp/` and its
`images/` subdirectory with `moha` ownership (see the setup steps below). The
workflow then makes a consistent SQLite backup of the
existing database into `travel_project.db`, and copies existing
`data/images/` files into the persistent image directory. It configures the
protected `.env` file with `DB_PATH=/var/lib/smartdestinationapp/travel_project.db`
and `SMARTDESTINATION_IMAGE_DIR=/var/lib/smartdestinationapp/images`.

The workflow restores only the tracked seed database in the Git checkout after
the live copy has been made. Later Git pulls do not replace the persistent
database or images. Keep regular backups of both persistent paths.

## Admin uploads

Admin uploads accept validated JPG, PNG and WEBP files under 5 MB, normalize
them to optimized JPEGs, and save them under the persistent image directory.
SQLite stores the relative `data/images/<filename>` reference, served by the
existing `/media/images/` endpoint. No GitHub token or image branch is needed
for self-hosted uploads.

## Safety

- Deployment targets only `/var/www/smartdestinationapp` and the
  `smartdestinationapp-api` systemd service.
- It does not change Apache virtual hosts, firewall rules, other MOHA sites,
  MySQL, Webmin, or VPN services.
- `git pull --ff-only` fails safely if the server checkout has diverged.
- The database is integrity-checked before being adopted as persistent storage.
