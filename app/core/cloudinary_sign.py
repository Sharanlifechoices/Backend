"""Cloudinary upload signatures (https://cloudinary.com/documentation/authentication_signatures).

The browser uploads the picture straight to Cloudinary, but only with parameters this server signed,
so the API secret never leaves the server and nobody without an admin sign-in can upload.
"""

from __future__ import annotations

import hashlib
import time
from typing import Optional

from app.core.config import settings


def sign_params(params: dict, api_secret: str) -> str:
    to_sign = "&".join(f"{k}={params[k]}" for k in sorted(params) if params[k] not in ("", None))
    return hashlib.sha1((to_sign + api_secret).encode()).hexdigest()


def signature(now: Optional[float] = None) -> Optional[dict]:
    if not (settings.cloudinary_api_key and settings.cloudinary_api_secret and settings.cloudinary_cloud_name):
        return None
    params = {"timestamp": int(now if now is not None else time.time()), "folder": settings.cloudinary_upload_folder}
    return {
        "enabled": True,
        "cloud_name": settings.cloudinary_cloud_name,
        "api_key": settings.cloudinary_api_key,
        **params,
        "signature": sign_params(params, settings.cloudinary_api_secret),
    }
