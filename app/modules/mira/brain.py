"""One Mira turn: Claude (Anthropic Messages API) with Mira's tools, looping until she has a reply."""

from __future__ import annotations

import logging

import httpx

from app.core.config import settings
from app.core.logging_setup import log_event
from app.modules.mira.prompt import system_prompt
from app.modules.mira.tools import TOOLS, Context, run_tool

_log = logging.getLogger("mira")
API_URL = "https://api.anthropic.com/v1/messages"
MAX_STEPS = 6
FALLBACK = ("Thank you for your message. I'm having a little trouble right now - SharanJi's team will reply to you soon. "
            "🙏")


class BrainError(Exception):
    pass


async def _call(messages: list[dict]) -> dict:
    payload = {"model": settings.mira_model, "max_tokens": 4000, "output_config": {"effort": "low"}, "system": system_prompt(), "tools": TOOLS,
               "messages": messages}
    headers = {"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    try:
        # No body logging: the messages are private chat text.
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(API_URL, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        raise BrainError(f"Anthropic unreachable: {type(exc).__name__}") from exc
    if resp.status_code >= 400:
        raise BrainError(f"Anthropic returned {resp.status_code}")
    return resp.json()


def as_messages(history: list[dict], new_text: str) -> list[dict]:
    """Stored turns -> alternating user/assistant messages that start with the user."""
    out: list[dict] = []
    for row in history + [{"role": "user", "content": {"text": new_text}}]:
        text = str((row.get("content") or {}).get("text") or "").strip()
        if not text:
            continue
        if out and out[-1]["role"] == row["role"]:
            out[-1]["content"] += "\n" + text
        else:
            out.append({"role": row["role"], "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


async def reply(ctx: Context, history: list[dict], text: str) -> str:
    messages = as_messages(history, text)
    for _ in range(MAX_STEPS):
        try:
            answer = await _call(messages)
        except BrainError as exc:
            log_event(_log, "mira model call failed", {"error": str(exc)}, level=logging.ERROR)
            return FALLBACK
        blocks = answer.get("content") or []
        uses = [b for b in blocks if b.get("type") == "tool_use"]
        if not uses:
            said = "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
            return said or FALLBACK
        messages.append({"role": "assistant", "content": blocks})
        results = []
        for b in uses:
            out = await run_tool(ctx, b.get("name", ""), b.get("input") or {})
            results.append({"type": "tool_result", "tool_use_id": b.get("id"), "content": _json(out)})
        messages.append({"role": "user", "content": results})
    return FALLBACK


def _json(v) -> str:
    import json

    return json.dumps(v, ensure_ascii=False, default=str)
