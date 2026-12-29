"""Turns a catalog item's stored file reference into a short-lived URL the browser can fetch.

`catalog_items.pdf_url` holds one of:
  * ``storage://<bucket>/<path>``: a file in Supabase Storage (the bucket should be private);
  * a Supabase public-object URL (``.../storage/v1/object/public/<bucket>/<path>``), as written by
    older migrations: it is signed the same way, so it keeps working once the bucket is made private;
  * anything else (the old Cloudinary links): returned unchanged, with a warning, until
    `python -m app.tools.secure_downloads` has moved that file.
"""

from __future__ import annotations

import logging
import re
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.core.logging_setup import log_event

_log = logging.getLogger(__name__)

SIGNED_URL_SECONDS = 300
_PUBLIC_OBJECT = re.compile(r"/storage/v1/object/public/([^/]+)/(.+)$")


class StorageError(Exception):
    pass


def storage_ref(file_ref: str) -> tuple[str, str] | None:
    """(bucket, path) for a file we can sign, else None."""
    if file_ref.startswith("storage://"):
        bucket, _, path = file_ref.removeprefix("storage://").partition("/")
        return (bucket, path) if bucket and path else None
    base = settings.supabase_url
    if base and file_ref.startswith(base):
        m = _PUBLIC_OBJECT.search(file_ref[len(base):])
        if m:
            return m.group(1), m.group(2)
    return None


async def signed_file_url(file_ref: str, save_as: str = "") -> str:
    ref = storage_ref(file_ref)
    if ref is None:
        log_event(_log, "download served from an unprotected file", {"host": httpx.URL(file_ref).host}, level=logging.WARNING)
        return file_ref
    bucket, path = ref
    key = settings.supabase_service_role_key
    async with httpx.AsyncClient(timeout=settings.supabase_http_timeout) as client:
        resp = await client.post(
            f"{settings.supabase_url}/storage/v1/object/sign/{quote(bucket)}/{quote(path, safe='/')}",
            headers={"Authorization": f"Bearer {key}", "apikey": key},
            json={"expiresIn": SIGNED_URL_SECONDS},
        )
    if resp.status_code != 200 or "signedURL" not in (resp.json() if resp.content else {}):
        raise StorageError(f"sign failed: HTTP {resp.status_code}")
    signed = resp.json()["signedURL"]
    sep = "&" if "?" in signed else "?"
    return f"{settings.supabase_url}/storage/v1{signed}{sep}download={quote(save_as)}"  # empty = save under the file's own name
