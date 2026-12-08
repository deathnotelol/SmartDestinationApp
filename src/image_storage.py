"""Persistent destination image storage.

Uploaded images are stored locally for development and committed to the
repository so Streamlit Cloud restarts do not discard them. The image manifest
is the durable lookup used by the destination catalogue.
"""
import base64
import csv
import io
import json
import os
import re
import uuid
from typing import Any, Dict, List, Tuple

import requests
import streamlit as st

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_REPOSITORY = "deathnotelol/SmartDestinationApp"
DEFAULT_BRANCH = "main"
MANIFEST_PATH = "data/supporting/destination_images.csv"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _github_settings() -> Tuple[str, str, str]:
    try:
        token = str(st.secrets.get("GITHUB_TOKEN", "")).strip()
        repository = str(st.secrets.get("GITHUB_REPOSITORY", DEFAULT_REPOSITORY)).strip()
        branch = str(st.secrets.get("GITHUB_BRANCH", DEFAULT_BRANCH)).strip()
    except Exception:
        token, repository, branch = "", DEFAULT_REPOSITORY, DEFAULT_BRANCH
    return token, repository, branch or DEFAULT_BRANCH


def _api_request(method: str, url: str, token: str, **kwargs):
    headers = kwargs.pop("headers", {})
    headers.update({
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    response = requests.request(method, url, headers=headers, timeout=30, **kwargs)
    if response.status_code not in (200, 201):
        try:
            detail = response.json().get("message", response.text[:300])
        except Exception:
            detail = response.text[:300]
        raise RuntimeError(f"GitHub storage request failed ({response.status_code}): {detail}")
    return response.json()


def persist_destination_images(
    uploaded_files: Any,
    destination_id: str,
    destination_name: str,
    state_region: str = "",
    town_or_area: str = "",
    existing_images: List[str] = None,
) -> Tuple[List[str], str]:
    """Commit uploaded image bytes and update the destination image manifest.

    Returns the complete image URL list and a persistence status message.
    Requires a GitHub token with Contents read/write access in Streamlit secrets.
    """
    if not uploaded_files:
        return list(existing_images or []), "No new images uploaded."

    if not isinstance(uploaded_files, (list, tuple)):
        uploaded_files = [uploaded_files]

    token, repository, branch = _github_settings()
    if not token:
        raise RuntimeError(
            "Persistent image storage is not configured. Add GITHUB_TOKEN to "
            "Streamlit Secrets (Contents: Read and write). Images cannot be "
            "guaranteed to survive a Streamlit Cloud restart without it."
        )

    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", str(destination_id)).strip("_") or "destination"
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", str(destination_name).lower()).strip("_") or "place"
    api_root = f"https://api.github.com/repos/{repository}/contents"
    raw_root = f"https://raw.githubusercontent.com/{repository}/{branch}"
    saved_urls = list(existing_images or [])

    for uploaded in uploaded_files:
        original_name = str(getattr(uploaded, "name", "photo.jpg"))
        ext = os.path.splitext(original_name)[1].lower()
        if ext not in IMAGE_EXTENSIONS:
            raise ValueError(f"Unsupported image extension: {ext or 'unknown'}")
        payload = uploaded.getvalue() if hasattr(uploaded, "getvalue") else bytes(uploaded)
        if not payload:
            continue
        if len(payload) > 8 * 1024 * 1024:
            raise ValueError(f"{original_name} is larger than 8 MB. Please resize it first.")

        filename = f"{safe_name}_{uuid.uuid4().hex[:10]}{ext}"
        repo_path = f"data/images/{safe_id}/{filename}"
        _api_request(
            "PUT",
            f"{api_root}/{repo_path}",
            token,
            json={
                "message": f"Add destination photo for {destination_name}",
                "content": base64.b64encode(payload).decode("ascii"),
                "branch": branch,
            },
        )
        saved_urls.append(f"{raw_root}/{repo_path}")

        # Also keep a local copy for local development. The durable copy is
        # the committed repository image referenced by the manifest.
        local_dir = os.path.join(BASE_DIR, "data", "images", safe_id)
        os.makedirs(local_dir, exist_ok=True)
        with open(os.path.join(local_dir, filename), "wb") as image_file:
            image_file.write(payload)

    saved_urls = list(dict.fromkeys(saved_urls))
    manifest_response = _api_request(
        "GET", f"{api_root}/{MANIFEST_PATH}?ref={branch}", token
    )
    manifest_bytes = base64.b64decode(manifest_response["content"])
    manifest_text = manifest_bytes.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(manifest_text))
    fieldnames = list(reader.fieldnames or [])
    rows = list(reader)
    required_fields = [
        "destination_id", "destination_name", "state_region", "town_or_area",
        "image_path", "source_url", "photographer", "license", "attribution",
        "is_primary", "image_status", "verification_status", "notes",
    ]
    for field in required_fields:
        if field not in fieldnames:
            fieldnames.append(field)

    row = next((item for item in rows if item.get("destination_id") == str(destination_id)), None)
    if row is None:
        row = {field: "" for field in fieldnames}
        rows.append(row)
    row.update({
        "destination_id": str(destination_id),
        "destination_name": destination_name,
        "state_region": state_region,
        "town_or_area": town_or_area,
        "image_path": json.dumps(saved_urls, ensure_ascii=False),
        "is_primary": "1",
        "image_status": "manual_upload",
        "verification_status": "manually_uploaded_by_project_team",
        "notes": "Manually uploaded project image; stored in repository data/images.",
    })

    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    _api_request(
        "PUT",
        f"{api_root}/{MANIFEST_PATH}",
        token,
        json={
            "message": f"Update image manifest for {destination_name}",
            "content": base64.b64encode(output.getvalue().encode("utf-8")).decode("ascii"),
            "sha": manifest_response["sha"],
            "branch": branch,
        },
    )
    return saved_urls, f"Saved {len(saved_urls)} image(s) to GitHub repository {repository}/{branch}."
