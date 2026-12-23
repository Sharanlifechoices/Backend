"""GET /downloads/{order_item_id}: the only way to reach a paid book or course file.

Opened straight from an email or the website, so it answers with a small page (not JSON) when the
link cannot be used. GET changes nothing, so mail scanners that prefetch links do no harm.
"""

from __future__ import annotations

import logging
from html import escape

from fastapi import APIRouter, Depends, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.config import settings
from app.core.logging_setup import log_event
from app.core.rate_limit import rate_limit
from app.modules.cart.router import warm_catalog
from app.modules.catalog.repo import CatalogRepo
from app.modules.catalog.types import is_deliverable
from app.modules.downloads.links import check_link
from app.modules.downloads.storage import signed_file_url
from app.modules.orders.repo import OrdersRepo, get_orders_repo

_log = logging.getLogger(__name__)
router = APIRouter(tags=["downloads"])

_NO_STORE = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}


def _page(title: str, message: str, status_code: int) -> HTMLResponse:
    profile = f"{settings.frontend_url}/profile"
    html = (
        '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="robots" content="noindex">'
        f"<title>{escape(title)}</title><style>body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#050510;"
        "color:#f8f7ff;font-family:Arial,sans-serif}.c{max-width:440px;margin:16px;padding:32px;background:#0f0f2d;border-radius:16px;"
        "text-align:center}h1{color:#d4a853;font-size:22px}a.b{display:inline-block;margin-top:16px;padding:12px 24px;"
        "border-radius:999px;background:#d4a853;color:#1a1204;font-weight:bold;text-decoration:none;"
        f'font-size:15px}}</style></head><body><div class="c"><h1>{escape(title)}</h1><p>{escape(message)}</p>'
        f'<a class="b" href="{escape(profile, quote=True)}">Go to My purchases</a></div></body></html>'
    )
    return HTMLResponse(html, status_code=status_code, headers=_NO_STORE)


_EXPIRED = ("This download link has expired",
            "For your security, download links only work for a limited time. Sign in (or create an account with the "
            "email you bought with) and open My purchases on your profile for a fresh link. If you need help, just reply to your order email.")
_INVALID = ("This download link is not valid",
            "The link looks incomplete or was changed. Please use the link from your order email, or sign in and open "
            "My purchases on your profile.")
_UNAVAILABLE = ("We could not prepare your download",
                "Something went wrong on our side. Please try again in a few minutes, or reply to your order email and we "
                "will send your copy.")


@router.get("/downloads/{order_item_id}", response_class=HTMLResponse,
            dependencies=[Depends(rate_limit("downloads", 30, 600))])
async def download(
    order_item_id: str,
    exp: int = Query(default=0),
    sig: str = Query(default="", max_length=128),
    repo: OrdersRepo = Depends(get_orders_repo),
    catalog: CatalogRepo = Depends(warm_catalog),
):
    state = check_link(order_item_id, exp, sig)
    if state != "ok":
        log_event(_log, "download link refused", {"order_item_id": order_item_id[:64], "reason": state}, level=logging.WARNING)
        return _page(*(_EXPIRED if state == "expired" else _INVALID), status_code=410 if state == "expired" else 403)

    line = await run_in_threadpool(repo.item_for_download, order_item_id)
    # the link was signed by us, but the order must still be paid (e.g. not refunded and re-marked) at download time
    if not line or line.get("order_status") != "paid" or not is_deliverable(line.get("type", "")):
        log_event(_log, "download refused: not a paid deliverable", {"order_item_id": order_item_id}, level=logging.WARNING)
        return _page(*_INVALID, status_code=403)
    file_ref = (catalog.get(line["item_id"]) or {}).get("pdf_url")
    if not file_ref:
        log_event(_log, "download has no file", {"item_id": line["item_id"]}, level=logging.ERROR)
        return _page(*_UNAVAILABLE, status_code=503)
    try:
        target = await signed_file_url(file_ref)
    except Exception as exc:  # StorageError or a network hiccup: a friendly page, never a stack trace
        log_event(_log, "download signing failed", {"item_id": line["item_id"], "error": type(exc).__name__}, level=logging.ERROR)
        return _page(*_UNAVAILABLE, status_code=503)
    log_event(_log, "download served", {"order_item_id": order_item_id, "item_id": line["item_id"]})
    return RedirectResponse(target, status_code=302, headers=_NO_STORE)
