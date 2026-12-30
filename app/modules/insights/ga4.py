"""Google Analytics 4 numbers for the Insights tab (read-only).

Setup (one time, by the owner): a Google Cloud service account with the "Google Analytics Data API"
enabled, added as a Viewer on the GA4 property. Then on Render set GA4_PROPERTY_ID (the numeric
property id, not the G-... measurement id) and GA4_SERVICE_ACCOUNT_JSON (the whole key file).
Without them the tab simply says "not connected yet".
"""

from __future__ import annotations

import json
import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Optional

import httpx
import jwt

from app.core.config import settings
from app.core.logging_setup import log_event

_log = logging.getLogger("insights.ga4")
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/analytics.readonly"
API = "https://analyticsdata.googleapis.com/v1beta/properties/{pid}:runReport"
EVENTS = ("numbersayso_reading", "numbersayso_buy_book", "whatsapp_click", "email_click", "generate_lead", "sign_up", "newsletter_signup",
          "add_to_cart", "begin_checkout", "purchase", "wiztec_pitch_play", "wiztec_whatsapp_click", "karmic_calculate",
          "tarot_reading", "tarot_buy_book")
# Pages that count as "the shop" for campaign reporting (any language prefix).
SHOP_PAGES = r"/(shop|books|courses)(/|$)"
CACHE_SECONDS = 1800
# The website's languages: the page address starts with /zh, /ja or /es, anything else is English.
LANGS = ("en", "zh", "ja", "es")
_LANG_PAGES = r"^/(zh|ja|es)(/|$)"
# Counted per language: key in the answer -> GA4 event.
LANG_EVENTS = {"readings": "numbersayso_reading", "tarot_readings": "tarot_reading", "tarot_video_plays": "tarot_video_play",
               "sign_language_plays": "sign_language_play"}

_cache: dict[int, tuple[float, dict]] = {}
_token: tuple[float, str] = (0.0, "")


def configured() -> bool:
    return bool(settings.ga4_property_id and settings.ga4_service_account_json)


async def _access_token(client: httpx.AsyncClient) -> str:
    global _token
    if _token[1] and _token[0] > time.time() + 60:
        return _token[1]
    key = json.loads(settings.ga4_service_account_json)
    now = int(time.time())
    assertion = jwt.encode(
        {"iss": key["client_email"], "scope": SCOPE, "aud": TOKEN_URL, "iat": now, "exp": now + 3600},
        key["private_key"], algorithm="RS256",
    )
    resp = await client.post(TOKEN_URL, data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
    resp.raise_for_status()
    body = resp.json()
    _token = (time.time() + int(body.get("expires_in", 3600)), body["access_token"])
    return _token[1]


async def _report(client: httpx.AsyncClient, token: str, body: dict) -> list[dict]:
    resp = await client.post(API.format(pid=settings.ga4_property_id), json=body, headers={"Authorization": f"Bearer {token}"})
    if resp.status_code >= 400:
        raise RuntimeError(f"GA4 {resp.status_code}: {resp.text[:200]}")
    rows = resp.json().get("rows") or []
    return [{"d": [v.get("value", "") for v in r.get("dimensionValues", [])], "m": [v.get("value", "0") for v in r.get("metricValues", [])]} for r in rows]


def language_of(path: Optional[str]) -> str:
    """'zh' for /zh and /zh/books, 'en' for every page without a language in its address."""
    first = (path or "").split("?")[0].strip("/").split("/")[0].lower()
    return first if first in LANGS[1:] else "en"


def _lang_filter(lang: str) -> dict:
    if lang == "en":  # every public page that is not in another language
        return {"notExpression": {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "PARTIAL_REGEXP", "value": _LANG_PAGES}}}}
    return {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "PARTIAL_REGEXP", "value": f"^/{lang}(/|$)"}}}


async def _languages(client: httpx.AsyncClient, token: str, rng: list[dict]) -> list[dict]:
    """[{language, visitors, views, readings, ...}] in LANGS order. Someone who reads two languages counts once in each."""
    out = {}
    for lang in LANGS:
        rows = await _report(client, token, {"dateRanges": rng, "metrics": [{"name": "activeUsers"}, {"name": "screenPageViews"}],
                                             "dimensionFilter": _lang_filter(lang)})
        m = rows[0]["m"] if rows else ["0", "0"]
        out[lang] = {"language": lang, "visitors": int(m[0]), "views": int(m[1]), **{k: 0 for k in LANG_EVENTS}}
    events = await _report(client, token, {"dateRanges": rng, "dimensions": [{"name": "eventName"}, {"name": "pagePath"}],
                                           "metrics": [{"name": "eventCount"}], "limit": 10000,
                                           "dimensionFilter": {"filter": {"fieldName": "eventName", "inListFilter": {"values": list(LANG_EVENTS.values())}}}})
    keys = {v: k for k, v in LANG_EVENTS.items()}
    for r in events:
        out[language_of(r["d"][1])][keys[r["d"][0]]] += int(r["m"][0])
    return list(out.values())


def channel_label(ga_channel: str) -> str:
    c = ga_channel.lower()
    if "social" in c:
        return "social"
    if "search" in c:
        return "search"
    if "direct" in c:
        return "direct"
    if "email" in c:
        return "email"
    if "referral" in c:
        return "referral"
    if "video" in c:
        return "video"
    return "other"


def campaign_rows(campaigns: list[dict], shop: list[dict]) -> list[dict]:
    """[{campaign, sessions, shop_views}] from the campaign report and the campaign x shop-page report."""
    views: dict[str, int] = {}
    for r in shop:
        views[r["d"][0]] = views.get(r["d"][0], 0) + int(r["m"][0])
    out = {r["d"][0]: {"campaign": r["d"][0], "sessions": int(r["m"][0]), "shop_views": views.get(r["d"][0], 0)} for r in campaigns}
    for c, v in views.items():
        out.setdefault(c, {"campaign": c, "sessions": 0, "shop_views": v})
    return list(out.values())


async def fetch(days: int) -> dict:
    """{configured, visitors, sessions, daily, channels, sources, events} or {configured, error}."""
    if not configured():
        return {"configured": False}
    hit = _cache.get(days)
    if hit and hit[0] > time.time():
        return hit[1]
    start = f"{days}daysAgo"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            token = await _access_token(client)
            rng = [{"startDate": start, "endDate": "today"}]
            totals = await _report(client, token, {"dateRanges": rng, "metrics": [{"name": "activeUsers"}, {"name": "sessions"}, {"name": "newUsers"}]})
            daily = await _report(client, token, {"dateRanges": rng, "dimensions": [{"name": "date"}], "metrics": [{"name": "activeUsers"}],
                                                  "orderBys": [{"dimension": {"dimensionName": "date"}}]})
            channels = await _report(client, token, {"dateRanges": rng, "dimensions": [{"name": "sessionDefaultChannelGroup"}],
                                                     "metrics": [{"name": "sessions"}, {"name": "activeUsers"}]})
            sources = await _report(client, token, {"dateRanges": rng, "dimensions": [{"name": "sessionSource"}],
                                                    "metrics": [{"name": "sessions"}], "limit": 10,
                                                    "orderBys": [{"metric": {"metricName": "sessions"}, "desc": True}]})
            events = await _report(client, token, {"dateRanges": rng, "dimensions": [{"name": "eventName"}], "metrics": [{"name": "eventCount"}],
                                                   "dimensionFilter": {"filter": {"fieldName": "eventName", "inListFilter": {"values": list(EVENTS)}}}})
            # Extra reports (WizTec page, campaigns): if one fails, the main numbers above still show.
            try:
                wiztec = await _report(client, token, {"dateRanges": rng, "dimensions": [{"name": "pagePath"}],
                                                       "metrics": [{"name": "screenPageViews"}, {"name": "activeUsers"}],
                                                       "dimensionFilter": {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "CONTAINS", "value": "/wiztec"}}}})
                tarot = await _report(client, token, {"dateRanges": rng, "dimensions": [{"name": "pagePath"}],
                                                      "metrics": [{"name": "screenPageViews"}, {"name": "activeUsers"}],
                                                      "dimensionFilter": {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "CONTAINS", "value": "tarot"}}}})
                campaigns = await _report(client, token, {"dateRanges": rng, "dimensions": [{"name": "sessionCampaignName"}],
                                                          "metrics": [{"name": "sessions"}], "limit": 25,
                                                          "orderBys": [{"metric": {"metricName": "sessions"}, "desc": True}]})
                shop = await _report(client, token, {"dateRanges": rng, "dimensions": [{"name": "sessionCampaignName"}, {"name": "pagePath"}],
                                                     "metrics": [{"name": "screenPageViews"}], "limit": 500,
                                                     "dimensionFilter": {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "PARTIAL_REGEXP", "value": SHOP_PAGES}}}})
            except Exception as exc:
                log_event(_log, "ga4 extra report failed", {"error": str(exc)[:200]}, level=logging.WARNING)
                wiztec, tarot, campaigns, shop = [], [], [], []
            try:
                languages = await _languages(client, token, rng)
            except Exception as exc:
                log_event(_log, "ga4 language report failed", {"error": str(exc)[:200]}, level=logging.WARNING)
                languages = None  # not counted, which is not the same as nobody came
    except Exception as exc:
        log_event(_log, "ga4 report failed", {"error": str(exc)[:200]}, level=logging.WARNING)
        return {"configured": True, "error": "Google Analytics did not answer. Check the property id and that the service account is a Viewer."}
    t = totals[0]["m"] if totals else ["0", "0", "0"]
    out = {
        "configured": True,
        "visitors": int(t[0]), "sessions": int(t[1]), "new_visitors": int(t[2]),
        "daily": [{"date": f"{r['d'][0][:4]}-{r['d'][0][4:6]}-{r['d'][0][6:]}", "visitors": int(r["m"][0])} for r in daily],
        "channels": sorted(({"channel": r["d"][0], "sessions": int(r["m"][0]), "visitors": int(r["m"][1])} for r in channels), key=lambda r: -r["sessions"]),
        "sources": [{"source": r["d"][0], "sessions": int(r["m"][0])} for r in sources],
        "events": {e: 0 for e in EVENTS} | {r["d"][0]: int(r["m"][0]) for r in events},
        # /wiztec page views and (roughly, summed over language versions) visitors
        "wiztec_visits": sum(int(r["m"][0]) for r in wiztec),
        "wiztec_visitors": sum(int(r["m"][1]) for r in wiztec),
        # /tarot and /free-tarot page views (any language), excluding the course page /courses/tarot
        "tarot_visits": sum(int(r["m"][0]) for r in tarot if "/courses/" not in r["d"][0]),
        "campaigns": campaign_rows(campaigns, shop),
        "languages": languages,
    }
    _cache[days] = (time.time() + CACHE_SECONDS, out)
    return out
