"""Translated copies of the paid books and courses (Simplified Chinese, Japanese, Spanish).

English stays where it always was: `catalog_items.pdf_url`. A translation is simply a file in the same
private bucket, named so that no database change is needed:

    products/translations/<item_id>.<lang>.<unix time>-<random>.<pdf|zip>

The newest file of an item and language is the one buyers get, so uploading a corrected copy replaces
the old one for everybody, including people who bought earlier. Withdrawing moves the files to
products/translations-withdrawn/ (nothing is deleted).

The shop must keep working when storage does not answer: `available()` then falls back to what it last
knew, or to English only. A language is offered only when its file is really there.
"""

from __future__ import annotations

import logging
import re
import secrets
import threading
import time
from dataclasses import dataclass
from urllib.parse import quote

import httpx

from app.core.config import settings
from app.core.logging_setup import log_event

_log = logging.getLogger(__name__)

BUCKET = "products"
FOLDER = "translations"
WITHDRAWN = "translations-withdrawn"
LANGUAGES = {"zh": "Chinese", "ja": "Japanese", "es": "Spanish"}  # code -> word used in the saved file's name
EXTENSIONS = ("pdf", "zip")

_NAME = re.compile(r"^(?P<item>[a-z0-9-]+)\.(?P<lang>zh|ja|es)\.(?P<at>\d+)-[A-Za-z0-9_-]+\.(?P<ext>pdf|zip)$")
_TTL_SECONDS = 300
_RETRY_SECONDS = 30  # after a failed look, do not make every visitor wait for storage again
_PAGE = 1000


class TranslationError(Exception):
    """Storage said no, or did not answer."""


@dataclass(frozen=True)
class Translation:
    item_id: str
    lang: str
    uploaded_at: int
    ext: str
    path: str  # inside the bucket
    size: int = 0

    @property
    def ref(self) -> str:
        return f"storage://{BUCKET}/{self.path}"


def newest(rows: list[dict]) -> dict[tuple[str, str], Translation]:
    """The current file per (item, language) from a storage listing. Other names and empty files are ignored."""
    found: dict[tuple[str, str], Translation] = {}
    for row in rows:
        m = _NAME.match(row.get("name") or "")
        size = int((row.get("metadata") or {}).get("size") or 0)
        if not m or size <= 0:
            continue
        t = Translation(m["item"], m["lang"], int(m["at"]), m["ext"], f"{FOLDER}/{row['name']}", size)
        current = found.get((t.item_id, t.lang))
        if current is None or t.uploaded_at > current.uploaded_at:
            found[(t.item_id, t.lang)] = t
    return found


def file_name(title: str, lang: str, ext: str) -> str:
    """The name the buyer's copy is saved under, e.g. The-Old-Farts-Guide-to-Ayurveda-Japanese.zip"""
    plain = re.sub(r"[^A-Za-z0-9]+", "-", title.replace("'", "").replace("’", "")).strip("-")
    return f"{plain or 'My-LifeChoices'}-{LANGUAGES[lang]}.{ext}"


class TranslationStore:
    def __init__(self) -> None:
        self._files: dict[tuple[str, str], Translation] = {}
        self._next_look = 0.0
        self._lock = threading.Lock()

    # ---- storage calls ----------------------------------------------------------------
    def _call(self, method: str, path: str, body: dict | None = None) -> dict | list:
        base, key = settings.supabase_url.rstrip("/"), settings.supabase_service_role_key
        if not (base and key):
            raise TranslationError("storage is not configured")
        try:
            with httpx.Client(timeout=8) as client:
                resp = client.request(method, f"{base}/storage/v1{path}", json=body,
                                      headers={"Authorization": f"Bearer {key}", "apikey": key})
        except httpx.HTTPError as exc:
            raise TranslationError(type(exc).__name__) from exc
        if resp.status_code not in (200, 201):
            raise TranslationError(f"HTTP {resp.status_code}")
        return resp.json()

    def _list(self) -> list[dict]:
        rows: list[dict] = []
        while True:
            page = self._call("POST", f"/object/list/{BUCKET}",
                              {"prefix": FOLDER, "limit": _PAGE, "offset": len(rows), "sortBy": {"column": "name", "order": "asc"}})
            rows += page
            if len(page) < _PAGE:
                return rows

    # ---- reading ----------------------------------------------------------------------
    def refresh(self) -> dict[tuple[str, str], Translation]:
        """Look now and raise if storage does not answer (the admin page wants the truth, not the cache)."""
        self._files = newest(self._list())
        self._next_look = time.monotonic() + _TTL_SECONDS
        return self._files

    def available(self) -> dict[tuple[str, str], Translation]:
        """Cached and never raises. Blocking on a refresh: call it from a worker thread."""
        # Only the very first look makes others wait; later ones serve what is known while one caller refreshes.
        if time.monotonic() >= self._next_look and self._lock.acquire(blocking=self._next_look == 0.0):
            try:
                if time.monotonic() >= self._next_look:
                    self.refresh()
            except Exception as exc:
                self._next_look = time.monotonic() + _RETRY_SECONDS
                log_event(_log, "could not list translated files", {"error": str(exc)[:100] or type(exc).__name__}, level=logging.ERROR)
            finally:
                self._lock.release()
        return self._files

    def for_item(self, item_id: str) -> dict[str, Translation]:
        files = self.available()
        return {lang: files[(item_id, lang)] for lang in LANGUAGES if (item_id, lang) in files}

    # ---- changing (admin only) --------------------------------------------------------
    def upload_url(self, item_id: str, lang: str, ext: str) -> str:
        """A one-time address the admin's browser sends the file to, so big files never pass through this server."""
        bucket = self._call("GET", f"/bucket/{BUCKET}")
        if not isinstance(bucket, dict) or bucket.get("public") is not False:
            raise TranslationError("bucket is public")  # a paid book must never land at a public address
        path = f"{FOLDER}/{item_id}.{lang}.{int(time.time())}-{secrets.token_urlsafe(9)}.{ext}"
        signed = self._call("POST", f"/object/upload/sign/{BUCKET}/{quote(path, safe='/')}", {})
        url = signed.get("url") if isinstance(signed, dict) else None
        if not url:
            raise TranslationError("no upload address returned")
        return f"{settings.supabase_url.rstrip('/')}/storage/v1{url}"

    def withdraw(self, item_id: str, lang: str) -> int:
        """Stop offering a language. Every version is moved, or the one before it would come back."""
        moved = 0
        for row in self._list():
            m = _NAME.match(row.get("name") or "")
            if m and (m["item"], m["lang"]) == (item_id, lang):
                self._call("POST", "/object/move", {"bucketId": BUCKET, "sourceKey": f"{FOLDER}/{row['name']}",
                                                    "destinationKey": f"{WITHDRAWN}/{row['name']}"})
                moved += 1
        self.refresh()
        return moved


_store = TranslationStore()


def get_translations() -> TranslationStore:
    return _store
