"""GET /downloads/{order_item_id}: the only way to reach a paid book or course file.

Opened straight from an email or the website, so it answers with a small page (not JSON) when the
link cannot be used. When the book also exists in other languages, the same link first shows a small page: a
button for the buyer's own language (`&ui=`, kept with the order) and links to the rest (`&lang=`). One purchase covers them all, so every link ever sent keeps working and also
reaches translations added later. GET changes nothing, so mail scanners that prefetch links do no harm.
"""

from __future__ import annotations

import logging
from html import escape
from typing import Literal, Optional
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.languages import HTML_LANG, known_lang, site_url, tr
from app.core.logging_setup import log_event
from app.core.rate_limit import rate_limit
from app.modules.cart.router import warm_catalog
from app.modules.catalog.repo import CatalogRepo
from app.modules.catalog.types import is_deliverable
from app.modules.downloads.links import check_link
from app.modules.downloads.storage import signed_file_url
from app.modules.downloads.translations import TranslationStore, file_name, get_translations
from app.modules.orders.repo import OrdersRepo, get_orders_repo

_log = logging.getLogger(__name__)
router = APIRouter(tags=["downloads"])

_NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def _page(title: str, message: str, status_code: int, buttons: str = "", ui: str = "en") -> HTMLResponse:
    """`buttons` is ready-made HTML; without it the page offers My purchases."""
    title, message = tr(ui, title), tr(ui, message)
    profile = site_url(ui, "/profile")
    buttons = buttons or f'<a class="b" href="{escape(profile, quote=True)}">{escape(tr(ui, "Go to My purchases"))}</a>'
    html = (
        f'<!doctype html><html lang="{HTML_LANG[ui]}"><head>'
        '<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="robots" content="noindex">'
        f"<title>{escape(title)}</title><style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#050510;"
        "color:#f8f7ff;font-family:Arial,sans-serif}.c{max-width:440px;margin:16px;padding:32px;background:#0f0f2d;border-radius:16px;"
        "text-align:center}h1{color:#d4a853;font-size:22px}a.b{display:inline-block;margin-top:16px;padding:12px 24px;"
        "border-radius:999px;background:#d4a853;color:#1a1204;font-weight:bold;text-decoration:none;"
        f'font-size:15px}}a.l{{display:block}}a.o{{color:#d4a853;display:inline-block;padding:8px 4px}}.s{{margin:24px 0 0;font-size:14px;color:#b0adc8}}</style></head><body><div class="c"><h1>{escape(title)}</h1><p>{escape(message)}</p>'
        f'{buttons}</div></body></html>'
    )
    return HTMLResponse(html, status_code=status_code, headers=_NO_STORE)


_EXPIRED = ("This download link has expired",
            "For your security, download links only work for a limited time. Sign in (or create an account with the "
            "email you bought with) and open My purchases on your profile for a fresh link. If you need help, just reply to your order email.")
_INVALID = ("This download link is not valid",
            "The link looks incomplete or was changed. Please use the link from your order email, or sign in and open "
            "My purchases on your profile.")
_NO_LANGUAGE = ("This language is not available right now",
                "Open the link from your order email again to see the languages you can download today.")
_UNAVAILABLE = ("We could not prepare your download",
                "Something went wrong on our side. Please try again in a few minutes, or reply to your order email and we "
                "will send your copy.")


# Each language is named in itself, so a reader recognises it whatever page they came from.
_LABELS = {"en": ("en", "English"), "zh": ("zh-Hans", "简体中文"), "ja": ("ja", "日本語"), "es": ("es", "Español")}


def _ready(title: str, order_item_id: str, exp: int, sig: str, langs: list[str], ui: str) -> HTMLResponse:
    """The buyer's own language is the one big button; English and the rest stay one tap away, in case they prefer them."""
    def link(code: str, css: str, text: str) -> str:
        tag = _LABELS[code][0]
        href = f"/downloads/{order_item_id}?{urlencode({'exp': exp, 'sig': sig, 'lang': code, **({} if ui == 'en' else {'ui': ui})})}"
        return f'<a class="{css}" lang="{tag}" href="{escape(href, quote=True)}">{escape(text)}</a>'
    own = ui if ui in langs else "en"
    message = ("Your copy is ready in English. It is not available in your language yet."
               if own != ui else "Your copy is ready.")
    others = " · ".join(link(c, "o", _LABELS[c][1]) for c in langs if c != own)
    return _page(title, message, 200,
                 link(own, "b l", tr(ui, "Download in {language}", language=_LABELS[own][1]))
                 + f'<p class="s">{escape(tr(ui, "Prefer another language? They are all included:"))}<br>{others}</p>', ui)


@router.get("/downloads/{order_item_id}", response_class=HTMLResponse,
            dependencies=[Depends(rate_limit("downloads", 30, 600))])
async def download(
    order_item_id: str,
    exp: int = Query(default=0),
    sig: str = Query(default="", max_length=128),
    lang: Optional[Literal["en", "zh", "ja", "es"]] = Query(default=None),
    ui: str = Query(default="en", max_length=16),
    repo: OrdersRepo = Depends(get_orders_repo),
    catalog: CatalogRepo = Depends(warm_catalog),
    translations: TranslationStore = Depends(get_translations),
):
    ui = known_lang(ui)
    state = check_link(order_item_id, exp, sig)
    if state != "ok":
        log_event(_log, "download link refused", {"order_item_id": order_item_id[:64], "reason": state}, level=logging.WARNING)
        return _page(*(_EXPIRED if state == "expired" else _INVALID), status_code=410 if state == "expired" else 403, ui=ui)

    line = await run_in_threadpool(repo.item_for_download, order_item_id)
    # the link was signed by us, but the order must still be paid (e.g. not refunded and re-marked) at download time
    if not line or line.get("order_status") != "paid" or not is_deliverable(line.get("type", "")):
        log_event(_log, "download refused: not a paid deliverable", {"order_item_id": order_item_id}, level=logging.WARNING)
        return _page(*_INVALID, status_code=403, ui=ui)
    item = catalog.get(line["item_id"]) or {}
    others = await run_in_threadpool(translations.for_item, line["item_id"])
    if lang is None and others and item.get("pdf_url"):
        return _ready(item.get("title") or "Your download", order_item_id, exp, sig, ["en", *others], ui)
    picked = others.get(lang) if lang else None
    if lang not in (None, "en") and picked is None:  # withdrawn since the page was opened: never hand over a different language
        log_event(_log, "download language not available", {"item_id": line["item_id"], "lang": lang}, level=logging.WARNING)
        return _page(*_NO_LANGUAGE, status_code=404, ui=ui)
    file_ref = picked.ref if picked else item.get("pdf_url")
    if not file_ref:
        log_event(_log, "download has no file", {"item_id": line["item_id"]}, level=logging.ERROR)
        return _page(*_UNAVAILABLE, status_code=503, ui=ui)
    try:
        target = await signed_file_url(file_ref, file_name(item.get("title") or "", picked.lang, picked.ext) if picked else "")
    except Exception as exc:  # StorageError or a network hiccup: a friendly page, never a stack trace
        log_event(_log, "download signing failed", {"item_id": line["item_id"], "error": type(exc).__name__}, level=logging.ERROR)
        return _page(*_UNAVAILABLE, status_code=503, ui=ui)
    log_event(_log, "download served", {"order_item_id": order_item_id, "item_id": line["item_id"], "lang": lang or "en"})
    return RedirectResponse(target, status_code=302, headers=_NO_STORE)
