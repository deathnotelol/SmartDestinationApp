# Destination image uploads — current permissions and scope

This document reflects the current FastAPI backend behavior. It supersedes the
earlier Streamlit-era notes, including the outdated 8 MB limit.

## Who can upload

Image uploads are **admin-only**. The endpoint is `POST /api/admin/images` and
requires a valid administrator session (`_require_admin`); standard users and
guests receive `401`/`403`. There is **no public upload path**.

## What is accepted

- Formats: JPEG (`.jpg`), PNG (`.png`) and WEBP (`.webp`). Other content types
  are rejected with `415`.
- Size: each file must be non-empty and **under 5 MB**. Larger files are
  rejected with `413`.
- Multiple files may be sent in one request.

## Where the file goes

1. The file is always written to the local `data/images/` directory with a
   random name.
2. If `GITHUB_REPOSITORY` and `GITHUB_TOKEN` are configured, the backend also
   commits the file to the repository and returns a durable
   `raw.githubusercontent.com` URL.
3. Without those environment variables, the endpoint returns a local
   `/media/images/<name>` path.

The response is a list of `{ "name", "url", "path" }` entries. The upload
endpoint stores the file only; attaching it to a destination still happens via
the destination create/update endpoint. In the Admin Dashboard, editing a
destination supports two modes: Add Photos (keep current images and append the
new uploads) and Replace all existing photos (use only the newly uploaded
images). Replace mode requires at least one selected new image and is explicit;
it is not enabled by default.

## Moderation scope

There is **no moderation, review, or approval workflow** at present. Submitted
images are written immediately and become available as soon as the media path
or returned URL is used. Uploading does not require a second reviewer, and
there is no quarantine state.

Public image upload and any new moderation workflow are intentionally out of
scope for Phase 2. This document records the existing administrator-only
behavior only.

## Configuration notes

To enable the optional GitHub commit path, configure a fine-grained token with
repository **Contents: Read and write** access:

```toml
GITHUB_TOKEN = "github_pat_your_token_here"
GITHUB_REPOSITORY = "deathnotelol/SmartDestinationApp"
GITHUB_BRANCH = "main"
```

Do not commit the token. If the GitHub call fails, the local copy is removed and
the endpoint returns `502` rather than claiming a durable save.

GitHub repository storage is suitable for this demo, not large-scale photo
hosting. A production deployment should move to object storage such as S3 or
Cloudinary.
