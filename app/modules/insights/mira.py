"""Mira's conversations from ElevenLabs, for the Insights tab (read-only, totals only).

Setup: in ElevenLabs create an API key with read access to Agents/Conversations, and on Render set
ELEVENLABS_API_KEY (and ELEVENLABS_AGENT_ID if Mira's agent id ever changes). Free: no extra cost.
"""

from __future__ import annotations

import logging
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import httpx

from app.core.config import settings
from app.core.logging_setup import log_event

_log = logging.getLogger("insights.mira")
URL = "https://api.elevenlabs.io/v1/convai/conversations"
CACHE_SECONDS = 900
MAX_PAGES = 20  # 2,000 conversations per period is plenty for now

_cache: dict[int, tuple[float, dict]] = {}


def configured() -> bool:
    return bool(settings.elevenlabs_api_key and settings.elevenlabs_agent_id)


def summarise(convs: list[dict]) -> dict:
    by_day = Counter()
    for c in convs:
        ts = c.get("start_time_unix_secs")
        if ts:
            by_day[datetime.fromtimestamp(int(ts), timezone.utc).date().isoformat()] += 1
    return {
        "conversations": len(convs),
        "minutes": round(sum(int(c.get("call_duration_secs") or 0) for c in convs) / 60, 1),
        "outcomes": dict(Counter(c.get("call_successful") or "unknown" for c in convs)),
        "languages": dict(Counter((c.get("main_language") or "unknown") for c in convs)),
        "channels": dict(Counter((c.get("conversation_initiation_source") or "unknown") for c in convs)),
        "by_day": [{"date": d, "count": n} for d, n in sorted(by_day.items())],
    }


async def fetch(days: int) -> dict:
    if not configured():
        return {"configured": False}
    hit = _cache.get(days)
    if hit and hit[0] > time.time():
        return hit[1]
    after = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
    convs: list[dict] = []
    params = {"agent_id": settings.elevenlabs_agent_id, "page_size": 100, "call_start_after_unix": after}
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            for _ in range(MAX_PAGES):
                resp = await client.get(URL, params=params, headers={"xi-api-key": settings.elevenlabs_api_key})
                if resp.status_code >= 400:
                    raise RuntimeError(f"ElevenLabs {resp.status_code}: {resp.text[:200]}")
                body = resp.json()
                convs.extend(body.get("conversations") or [])
                if not body.get("has_more") or not body.get("next_cursor"):
                    break
                params = {**params, "cursor": body["next_cursor"]}
    except Exception as exc:
        log_event(_log, "elevenlabs conversations failed", {"error": str(exc)[:200]}, level=logging.WARNING)
        return {"configured": True, "error": "ElevenLabs did not answer. Check the API key."}
    out = {"configured": True, **summarise(convs)}
    _cache[days] = (time.time() + CACHE_SECONDS, out)
    return out
