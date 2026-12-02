"""Who may use the admin panel: personal admin accounts.

An admin is an ordinary website account with a role in its Supabase `app_metadata` (only the server,
with the service-role key, can write that field, so a user can never give themselves a role).
Storing the role there means no new table or migration is needed.

Roles:
- owner: everything, including adding and removing admins. Sharan's account.
- admin: everything in the panel except managing the team and changing other admins' accounts.

Once an owner has signed in personally (password + emailed code) at least once, the old shared
admin secret stops working, unless ADMIN_SHARED_SECRET_FALLBACK is set as an emergency switch.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Optional, Protocol

from app.core.supabase_client import get_service_client

META_KEY = "lc_admin"
ROLES = ("owner", "admin")


@dataclass
class Member:
    user_id: str
    email: str
    role: str
    added_at: str = ""
    added_by: str = ""
    verified_at: str = ""  # first successful personal sign-in

    def public(self) -> dict:
        return asdict(self)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def member_from(user_id: str, email: str, app_metadata: Optional[dict]) -> Optional[Member]:
    info = (app_metadata or {}).get(META_KEY)
    if not isinstance(info, dict) or info.get("role") not in ROLES:
        return None
    return Member(user_id=user_id, email=(email or "").lower(), role=info["role"], added_at=info.get("added_at", ""),
                  added_by=info.get("added_by", ""), verified_at=info.get("verified_at", ""))


class TeamStore(Protocol):
    def member(self, user_id: str) -> Optional[Member]: ...
    def members(self) -> list[Member]: ...
    def user_id_for_email(self, email: str) -> Optional[str]: ...
    def save(self, user_id: str, info: Optional[dict]) -> None: ...


class SupabaseTeamStore:
    def __init__(self) -> None:
        self._admin = get_service_client()

    def member(self, user_id):
        user = self._admin.auth.admin.get_user_by_id(user_id).user
        return member_from(user.id, user.email, user.app_metadata) if user else None

    def members(self):
        found, page = [], 1
        while True:
            users = self._admin.auth.admin.list_users(page=page, per_page=1000)
            for u in users:
                m = member_from(u.id, u.email, u.app_metadata)
                if m:
                    found.append(m)
            if len(users) < 1000:
                return found
            page += 1

    def user_id_for_email(self, email):
        rows = self._admin.table("profiles").select("user_id").eq("email", email.lower()).limit(1).execute().data
        return rows[0]["user_id"] if rows else None

    def save(self, user_id, info):
        # app_metadata keys are merged by Supabase; setting ours to null removes the role.
        self._admin.auth.admin.update_user_by_id(user_id, {"app_metadata": {META_KEY: info}})


class Team:
    """Role lookups with a short cache (every admin call checks the caller is still on the team)."""

    MEMBER_TTL = 30.0
    STATUS_TTL = 300.0

    def __init__(self, store: TeamStore) -> None:
        self.store = store
        self._members: dict[str, tuple[float, Optional[Member]]] = {}
        self._owner_active: Optional[tuple[float, bool]] = None

    def clear(self) -> None:
        self._members.clear()
        self._owner_active = None

    def member(self, user_id: str) -> Optional[Member]:
        hit = self._members.get(user_id)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        m = self.store.member(user_id)
        self._members[user_id] = (time.monotonic() + self.MEMBER_TTL, m)
        return m

    def members(self) -> list[Member]:
        return sorted(self.store.members(), key=lambda m: (m.role != "owner", m.email))

    def owner_has_signed_in(self) -> bool:
        """True once any owner has completed a personal sign-in. Sticky: it never goes back to False."""
        hit = self._owner_active
        if hit and (hit[1] or hit[0] > time.monotonic()):
            return hit[1]
        active = any(m.role == "owner" and m.verified_at for m in self.store.members())
        self._owner_active = (time.monotonic() + self.STATUS_TTL, active)
        return active

    def has_owner(self) -> bool:
        return any(m.role == "owner" for m in self.store.members())

    def add(self, user_id: str, email: str, role: str, added_by: str) -> Member:
        existing = self.store.member(user_id)
        info = {"role": role, "added_at": existing.added_at if existing else _now_iso(), "added_by": added_by,
                "verified_at": existing.verified_at if existing else ""}
        self.store.save(user_id, info)
        self._members.pop(user_id, None)
        return Member(user_id=user_id, email=email.lower(), **info)

    def remove(self, user_id: str) -> None:
        self.store.save(user_id, None)
        self._members.pop(user_id, None)

    def mark_signed_in(self, member: Member) -> None:
        if member.verified_at:
            return
        member.verified_at = _now_iso()
        info = {k: v for k, v in member.public().items() if k not in ("user_id", "email")}
        self.store.save(member.user_id, info)
        self._members.pop(member.user_id, None)
        if member.role == "owner":
            self._owner_active = (0.0, True)


_team: Team | None = None


def get_team() -> Team:
    global _team
    if _team is None:
        _team = Team(SupabaseTeamStore())
    return _team
