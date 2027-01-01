"""Private, expiring download links for paid books and courses.

The real file sits in a private storage bucket. A buyer only ever sees a link to this API:

    {PUBLIC_API_URL}/downloads/{order_item_id}?exp=<unix time>&sig=<hmac>

The signature ties the link to one purchased line and one expiry time, so it cannot be edited to
reach another book or to live longer. When it is opened, the API checks the order is paid and
redirects to a storage URL that itself expires within minutes.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from urllib.parse import urlencode

from app.core.config import settings

EMAIL_LINK_DAYS = 7  # emailed links; afterwards "My purchases" on the profile mints a fresh one
PAGE_LINK_SECONDS = 24 * 3600  # links shown on the website (checkout success, profile)


def _key() -> bytes:
    # A dedicated secret if one is configured, otherwise one derived from the service-role key
    # (already secret, already on the server), so no new setting is needed to go live.
    material = settings.download_link_secret or settings.supabase_service_role_key or settings.otp_secret
    return hmac.new(material.encode(), b"lifechoices/download-links/v1", hashlib.sha256).digest()


def _sign(order_item_id: str, exp: int) -> str:
    return hmac.new(_key(), f"{order_item_id}.{exp}".encode(), hashlib.sha256).hexdigest()


def download_link(order_item_id: str, ttl_seconds: int, now: float | None = None, ui: str = "en") -> str:
    """`ui` is the buyer's language for the small pages shown on the way (not the language of the file)."""
    exp = int((now if now is not None else time.time()) + ttl_seconds)
    query = urlencode({"exp": exp, "sig": _sign(order_item_id, exp), **({} if ui == "en" else {"ui": ui})})
    return f"{settings.public_api_url}/downloads/{order_item_id}?{query}"


def check_link(order_item_id: str, exp: int, sig: str, now: float | None = None) -> str:
    """'ok', 'expired' or 'invalid'. The signature is checked first so an altered link never reads as merely expired."""
    if not hmac.compare_digest(_sign(order_item_id, exp), sig or ""):
        return "invalid"
    return "ok" if (now if now is not None else time.time()) < exp else "expired"
