"""Where a person first came from (the website's first-visit details), reduced to one simple channel label.

The browser keeps the first visit's utm_* tags, referrer host and landing path and sends them with a
sign-up, enquiry, Contact Us lead or checkout. Nothing personal is ever part of it.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from postgrest.exceptions import APIError
from pydantic import BaseModel, ConfigDict, Field, field_validator

_log = logging.getLogger("attribution")

CHANNELS = ("instagram", "facebook", "google", "youtube", "whatsapp", "email", "ai", "search", "direct", "website", "mira", "other")

_HOSTS = (
    ("instagram", ("instagram.", "ig.me")),
    ("facebook", ("facebook.", "fb.", "fb.me", "m.me", "messenger.")),
    ("youtube", ("youtube.", "youtu.be")),
    ("whatsapp", ("whatsapp.", "wa.me")),
    ("google", ("google.",)),
    ("ai", ("chatgpt.", "openai.", "perplexity.", "claude.ai", "gemini.", "copilot.")),
    ("search", ("bing.", "duckduckgo.", "yahoo.", "ecosia.", "yandex.", "baidu.")),
    ("email", ("mail.", "zoho.", "outlook.")),
)


def _clean(v, n: int) -> str:
    return re.sub(r"[\x00-\x1f<>]", "", str(v or "")).strip()[:n]


class Attribution(BaseModel):
    """First-visit details as the browser sends them. Unknown keys are ignored, every value is trimmed."""
    model_config = ConfigDict(extra="ignore")
    source: str = Field("", max_length=200)
    medium: str = Field("", max_length=200)
    campaign: str = Field("", max_length=200)
    content: str = Field("", max_length=200)
    referrer: str = Field("", max_length=300)   # host only
    landing: str = Field("", max_length=300)    # path only
    first_seen: str = Field("", max_length=40)

    @field_validator("*", mode="before")
    @classmethod
    def _trim(cls, v):
        return _clean(v, 300) if v is not None else ""

    @field_validator("referrer")
    @classmethod
    def _host_only(cls, v: str) -> str:
        v = re.sub(r"^[a-z]+://", "", v.lower())
        return v.split("/")[0].split("?")[0][:120]

    @field_validator("landing")
    @classmethod
    def _path_only(cls, v: str) -> str:
        return v.split("?")[0].split("#")[0][:120]  # query strings can carry emails from other sites' links

    def is_empty(self) -> bool:
        return not any(self.model_dump().values())


def channel_for(a: Optional[Attribution]) -> str:
    """One label per person for the dashboard. utm_source wins over the referrer; no data at all is 'direct'."""
    if a is None or a.is_empty():
        return ""
    tagged = f"{a.source} {a.medium}".lower()
    for label in ("instagram", "facebook", "youtube", "whatsapp", "google", "mira"):
        if label in tagged or (label == "instagram" and re.search(r"\big\b", tagged)) or (label == "facebook" and re.search(r"\bfb\b|\bmeta\b", tagged)):
            return label
    if "email" in tagged or "newsletter" in tagged:
        return "email"
    if a.source or a.medium:
        return "other"
    host = a.referrer
    if not host:
        return "direct"
    if host.endswith("my-lifechoices.com"):
        return "website"
    for label, needles in _HOSTS:
        if any(n in host for n in needles):
            return label
    return "other"


def attribution_fields(a: Optional[Attribution]) -> dict:
    """Columns to store with a row; empty when the browser sent nothing (older pages, blocked storage)."""
    if a is None or a.is_empty():
        return {}
    return {"channel": channel_for(a), "attribution": {k: v for k, v in a.model_dump().items() if v}}


def insert_tolerant(table, row: dict) -> list[dict]:
    """Insert `row`; if the database has not had migration 0018 yet (no channel/attribution columns),
    retry without those two so a missing migration can never block a sign-up, enquiry or payment."""
    try:
        return table.insert(row).execute().data
    except APIError as exc:
        if ("channel" in row or "attribution" in row) and ("column" in str(exc).lower() or getattr(exc, "code", "") in ("PGRST204", "42703")):
            _log.warning("attribution columns missing (run migration 0018); saved without them")
            return table.insert({k: v for k, v in row.items() if k not in ("channel", "attribution")}).execute().data
        raise
