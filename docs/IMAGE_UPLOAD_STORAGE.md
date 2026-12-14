# Destination image uploads

## Access and accepted files

Image uploads are admin-only through `POST /api/admin/images`. The endpoint
requires a valid administrator session; guests receive `401` and ordinary
users receive `403`.

Accepted formats are JPEG, PNG and WEBP. Each file must be non-empty and no
larger than 5 MB. The backend validates the image bytes, applies EXIF rotation,
removes metadata during optimization, resizes to a maximum 1600-pixel side,
and stores the result as JPEG. Multiple files may be uploaded in one request.

## Self-hosted production storage

On the MOHA server, `SMARTDESTINATION_IMAGE_DIR` points to
`/var/lib/smartdestinationapp/images`, outside the Git checkout. SQLite stores
a relative `data/images/<filename>` path and FastAPI serves it through
`/media/images/<filename>`.

This storage is persistent across Git pulls and application restarts. It does
not require a GitHub token, does not commit binary files to the repository, and
does not trigger a deployment when an administrator uploads a photo.

For local development, if `SMARTDESTINATION_IMAGE_DIR` is unset, images are
stored under the repository's `data/images/` directory.

## Optional GitHub image storage

The legacy optional GitHub storage integration remains available when
`GITHUB_REPOSITORY`, `GITHUB_TOKEN`, and a dedicated
`GITHUB_IMAGE_BRANCH` different from `GITHUB_BRANCH` are configured. The
image branch must not be the production deployment branch. On a self-hosted
server, leave these variables unset to use persistent local storage instead.

## Attaching images to destinations

The upload endpoint stores the file and returns its URL/path. The admin
destination create/update request attaches the selected image paths to the
destination record. Removing a photo from the destination editor removes its
association from that record; it does not automatically erase the physical
file, so files can be reused or manually cleaned up after checking references.

## Moderation

There is no moderation, review, or approval workflow. Only authenticated admins
can upload; uploaded images are available immediately after the destination
record is saved.
