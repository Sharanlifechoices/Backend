"""Personal admin logins: password + emailed code, the team, and retiring the shared secret."""

import re

import pytest
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.admin_auth import sign_token
from app.core.config import settings
from app.main import app
from app.modules.admin import login as admin_login
from app.modules.admin.repo import get_admin_repo
from app.modules.auth import backend as be
from app.modules.auth.backend import get_backend

SECRET = "shared-secret-for-tests"
SHARED = {"X-Admin-Secret": SECRET}


class FakeBackend:
    def __init__(self):
        self.users = {}  # email -> (user_id, password)
        self.passwords = {}
        self.signed_out = []

    def login(self, email, password):
        user = self.users.get(email.lower())
        if not user or user[1] != password:
            raise be.InvalidCredentials()
        return {"access_token": f"at-{user[0]}", "refresh_token": "rt", "expires_in": 3600, "token_type": "bearer", "user_id": user[0]}

    def sign_out(self, token):
        self.signed_out.append(token)

    def profile_by_id(self, user_id):
        return {"user_id": user_id, "full_name": "Test Person"}

    def set_password(self, user_id, password):
        self.passwords[user_id] = password


class FakeRepo:
    def __init__(self):
        self.deleted = []

    def get_profile(self, user_id):
        return {"user_id": user_id}

    def delete_user(self, user_id):
        self.deleted.append(user_id)

    def list_users(self, q, limit, offset):
        return [], 0


@pytest.fixture
def c(monkeypatch, team):
    rate_limit.reset_all()
    admin_login._used.clear()
    monkeypatch.setattr(settings, "admin_secret", SECRET)
    monkeypatch.setattr(settings, "admin_shared_secret_fallback", False)
    backend, repo, sent = FakeBackend(), FakeRepo(), []

    async def fake_send(**kw):
        sent.append(kw)

    monkeypatch.setattr(admin_login, "send_email", fake_send)
    app.dependency_overrides.update({get_backend: lambda: backend, get_admin_repo: lambda: repo})
    client = TestClient(app)
    client.backend, client.repo, client.sent, client.team = backend, repo, sent, team
    for email, uid in (("sharan@x.com", "u-sharan"), ("helper@x.com", "u-helper"), ("buyer@x.com", "u-buyer")):
        backend.users[email] = (uid, "Correct-horse-9")
        team.store.accounts[email] = uid
    yield client
    for dep in (get_backend, get_admin_repo):
        app.dependency_overrides.pop(dep, None)


def sign_in(c, email="sharan@x.com"):
    r = c.post("/admin-login/start", json={"email": email, "password": "Correct-horse-9"})
    assert r.status_code == 200, r.text
    code = re.search(r"\d{6}", c.sent[-1]["subject"]).group(0)
    r = c.post("/admin-login/verify", json={"challenge": r.json()["challenge"], "code": code})
    assert r.status_code == 200, r.text
    return {"X-Admin-Token": r.json()["token"]}


def make_owner(c):
    assert c.post("/admin/team", json={"email": "sharan@x.com", "role": "owner"}, headers=SHARED).status_code == 201


def test_switch_over_from_the_shared_password_to_a_personal_login(c):
    assert c.get("/admin-login/status").json() == {"shared_password_active": True}
    make_owner(c)
    # Being added is not enough: the shared password keeps working until the owner really signs in.
    assert c.get("/admin/users", headers=SHARED).status_code == 200

    h = sign_in(c)
    assert c.sent[-1]["to"] == "sharan@x.com" and c.backend.signed_out == ["at-u-sharan"]
    me = c.get("/admin/me", headers=h).json()
    assert me["email"] == "sharan@x.com" and me["role"] == "owner" and me["shared_password_active"] is False
    assert c.get("/admin/users", headers=h).status_code == 200
    # The shared password is now retired.
    assert c.get("/admin/users", headers=SHARED).status_code == 403
    assert c.get("/admin-login/status").json() == {"shared_password_active": False}


def test_emergency_switch_keeps_the_shared_password(c, monkeypatch):
    make_owner(c)
    sign_in(c)
    monkeypatch.setattr(settings, "admin_shared_secret_fallback", True)
    assert c.get("/admin/users", headers=SHARED).status_code == 200
    # ...and can repair the team.
    assert c.post("/admin/team", json={"email": "helper@x.com", "role": "owner"}, headers=SHARED).status_code == 201


def test_shared_password_can_only_add_the_first_owner(c):
    assert c.post("/admin/team", json={"email": "helper@x.com", "role": "admin"}, headers=SHARED).status_code == 403
    make_owner(c)
    assert c.post("/admin/team", json={"email": "helper@x.com", "role": "owner"}, headers=SHARED).status_code == 403
    assert c.post("/admin/team", json={"email": "nobody@x.com", "role": "owner"}, headers=SHARED).status_code == 403


def test_adding_needs_an_existing_website_account(c):
    assert c.post("/admin/team", json={"email": "nobody@x.com", "role": "owner"}, headers=SHARED).json()["detail"] .startswith("There is no website account")


def test_wrong_password_and_non_admin_accounts_are_refused(c):
    make_owner(c)
    r = c.post("/admin-login/start", json={"email": "sharan@x.com", "password": "Wrong-horse-9"})
    assert r.status_code == 401 and not c.sent
    r = c.post("/admin-login/start", json={"email": "buyer@x.com", "password": "Correct-horse-9"})
    assert r.status_code == 403 and r.json()["detail"] == admin_login.NOT_ADMIN and not c.sent


def test_wrong_codes_are_limited_and_a_code_works_once(c):
    make_owner(c)
    r = c.post("/admin-login/start", json={"email": "sharan@x.com", "password": "Correct-horse-9"})
    challenge = r.json()["challenge"]
    assert r.json()["sent_to"] == "sh****@x.com"
    code = re.search(r"\d{6}", c.sent[-1]["subject"]).group(0)
    wrong = "000000" if code != "000000" else "111111"
    assert c.post("/admin-login/verify", json={"challenge": challenge, "code": wrong}).json()["detail"] == admin_login.WRONG_CODE
    assert c.post("/admin-login/verify", json={"challenge": challenge, "code": code}).status_code == 200
    assert c.post("/admin-login/verify", json={"challenge": challenge, "code": code}).json()["detail"] == admin_login.CODE_EXPIRED

    r = c.post("/admin-login/start", json={"email": "sharan@x.com", "password": "Correct-horse-9"})
    challenge = r.json()["challenge"]
    codes = [c.post("/admin-login/verify", json={"challenge": challenge, "code": wrong}).status_code for _ in range(6)]
    assert codes[:4] == [400] * 4 and codes[-1] == 429


def test_expired_or_forged_tokens_are_refused(c):
    make_owner(c)
    h = sign_in(c)
    forged = h["X-Admin-Token"][:-3] + ("AAA" if not h["X-Admin-Token"].endswith("AAA") else "BBB")
    assert c.get("/admin/users", headers={"X-Admin-Token": forged}).status_code == 403
    expired = sign_token({"k": "session", "u": "u-sharan", "exp": 1})
    assert c.get("/admin/users", headers={"X-Admin-Token": expired}).status_code == 403
    # A sign-in challenge is not a session token.
    challenge = sign_token({"k": "challenge", "u": "u-sharan", "exp": 9999999999})
    assert c.get("/admin/users", headers={"X-Admin-Token": challenge}).status_code == 403


def test_owner_manages_the_team_and_removal_takes_effect(c):
    make_owner(c)
    owner = sign_in(c)
    assert c.post("/admin/team", json={"email": "helper@x.com"}, headers=owner).json()["role"] == "admin"
    helper = sign_in(c, "helper@x.com")
    team = c.get("/admin/team", headers=helper).json()
    assert [m["email"] for m in team["members"]] == ["sharan@x.com", "helper@x.com"] and team["can_manage"] is False

    # Helpers cannot manage the team or touch an owner's account; ordinary customers are fine.
    assert c.post("/admin/team", json={"email": "buyer@x.com"}, headers=helper).status_code == 403
    assert c.delete("/admin/team/u-sharan", headers=helper).status_code == 403
    assert c.put("/admin/users/u-sharan/password", json={"password": "Brand-new-pass-7"}, headers=helper).status_code == 403
    assert c.delete("/admin/users/u-sharan", headers=helper).status_code == 403
    # Customer passwords and account deletion are owner-only (a stolen helper sign-in cannot take over buyers).
    assert c.put("/admin/users/u-buyer/password", json={"password": "Brand-new-pass-7"}, headers=helper).status_code == 403
    assert c.delete("/admin/users/u-buyer", headers=helper).status_code == 403
    assert c.put("/admin/users/u-buyer/password", json={"password": "Brand-new-pass-7"}, headers=owner).status_code == 200

    # The owner cannot remove themselves (last owner), but can remove the helper, who is locked out at once.
    assert c.delete("/admin/team/u-sharan", headers=owner).status_code == 409
    assert c.delete("/admin/team/u-helper", headers=owner).status_code == 204
    assert c.get("/admin/users", headers=helper).status_code == 403


def test_owner_cannot_delete_their_own_account_from_the_panel(c):
    make_owner(c)
    owner = sign_in(c)
    assert c.delete("/admin/users/u-sharan", headers=owner).status_code == 409
    assert c.repo.deleted == []
