# Persistent manual destination image uploads

The Admin destination manager stores manually uploaded photos in two places:

1. A local copy under `data/images/` for local development.
2. A durable copy committed to the GitHub repository under `data/images/<destination-key>/`.

The durable image URLs are written to `data/supporting/destination_images.csv`. The destination loader overlays those manifest images when a local SQLite image path is missing, so images remain visible after Streamlit Cloud restarts or redeploys.

## Required GitHub token configuration

The Streamlit app needs a GitHub token to commit uploaded image files and update the manifest.

Create a fine-grained personal access token restricted to this repository, with **Contents: Read and write** permission. Do not put the token in source code or commit it.

### Streamlit Community Cloud

Open the app's **Settings → Secrets** and add:

```toml
GITHUB_TOKEN = "github_pat_your_token_here"
GITHUB_REPOSITORY = "deathnotelol/SmartDestinationApp"
GITHUB_BRANCH = "main"
```

### Local Codespace

Create `.streamlit/secrets.toml` (this file is ignored by Git) with the same TOML values. Restart Streamlit after adding it.

## Upload workflow

1. Open Admin → Manage Destinations.
2. Edit an existing destination or add a new one.
3. Upload JPG, JPEG, PNG or WEBP photos (maximum 8 MB each).
4. Save. The app commits each photo to `data/images/` and updates the image manifest.
5. Refresh the page. The destination loader reads the committed manifest and restores the image URLs.

For existing dataset destinations, the manifest uses the original ID (for example `MM019`). For manually created destinations, it uses `CUSTOM-<database-id>`.

## Notes and limitations

- Uploads require an internet connection and a token with repository Contents write access.
- Each successful upload creates Git commits. Do not upload very large batches repeatedly.
- GitHub repository storage is suitable for this project demo, not a large-scale photo hosting service. For production, use object storage such as S3 or Cloudinary.
- If the token is missing or invalid, the UI reports the storage error rather than claiming the image was saved permanently.
- Existing photos already stored only in a temporary local folder cannot be recovered after that folder has been discarded. Re-upload those photos once after configuring the token.
