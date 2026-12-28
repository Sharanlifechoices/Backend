"""Small date helpers shared by the CRM modules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional


def parse_ts(v) -> Optional[datetime]:
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def karmic(dob) -> Optional[int]:
    """Sharan's NumberSaySo number, 1-9: every digit of the date of birth added up until one digit is left.
    Same sum as the website (Frontend src/lib/karmic.js)."""
    s = str(dob or "")
    if len(s) < 10 or not s[:4].isdigit():
        return None
    n = sum(int(c) for c in s[:10] if c.isdigit())
    while n > 9:
        n = sum(int(c) for c in str(n))
    return n or None
