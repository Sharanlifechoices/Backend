import asyncio
import json
import logging

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core import rate_limit
from app.core.admin_auth import require_admin
from app.core.config import settings
from app.core.email import send_email
from app.core.logging_setup import REDACTED, JsonFormatter, redact
from app.core.passwords import password_failures
from app.core.request_logging import RequestLoggingMiddleware


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines: list[str] = []
        self.setFormatter(JsonFormatter())

    def emit(self, record):
        self.lines.append(self.format(record))


@pytest.fixture
def captured():
    handler = ListHandler()
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    yield handler
    root.removeHandler(handler)


def make_app():
    app = FastAPI()
    app.add_middleware(RequestLoggingMiddleware)

    @app.post("/login")
    async def login(body: dict):
        return {"ok": True, "access_token": "abc.def.ghi"}

    @app.get("/admin-only", dependencies=[Depends(require_admin)])
    async def admin_only():
        return {"ok": True}

    from app.modules.admin.team import Team, get_team
    from tests.conftest import FakeTeamStore
    team = Team(FakeTeamStore())
    app.dependency_overrides[get_team] = lambda: team
    return app


def test_redact_masks_sensitive_keys_recursively():
    out = redact({"email": "a@b.c", "password": "Hunter2!", "nested": {"otp": "123456", "refresh_token": "x"}, "code": "999"})
    assert out["email"] == "a@b.c"
    assert out["password"] == REDACTED
    assert out["nested"]["otp"] == REDACTED and out["nested"]["refresh_token"] == REDACTED
    assert out["code"] == REDACTED


def test_redact_masks_bearer_in_strings():
    assert "abc123" not in redact("Authorization failed for Bearer abc123.def")


def test_requests_and_responses_are_logged_without_secrets(captured):
    client = TestClient(make_app())
    resp = client.post("/login", json={"email": "a@b.c", "password": "Sup3rSecret!"}, headers={"Authorization": "Bearer topsecrettoken"})
    assert resp.status_code == 200
    assert resp.headers["x-request-id"]
    joined = "\n".join(captured.lines)
    assert "--> POST /login" in joined and "<-- 200 POST /login" in joined
    for secret in ("Sup3rSecret!", "topsecrettoken", "abc.def.ghi"):
        assert secret not in joined
    assert "a@b.c" in joined  # non-sensitive data is preserved
    # every line carries the same request id
    http_records = [json.loads(l) for l in captured.lines if json.loads(l)["logger"] == "http"]
    assert len(http_records) == 2  # one request line, one response line
    ids = {r["request_id"] for r in http_records}
    assert ids == {resp.headers["x-request-id"]}


def test_mock_email_logs_instead_of_sending(captured, monkeypatch):
    monkeypatch.setattr(settings, "email_mode", "mock")
    result = asyncio.run(send_email(to="x@y.z", subject="Hi", html="<b>123456</b>", kind="otp"))
    assert result.mode == "mock"
    assert any("[MOCK EMAIL]" in l and "123456" in l for l in captured.lines)


@pytest.mark.parametrize(
    "pw,expected_count",
    [("Abcdef1!", 0), ("abcdef1!", 1), ("ABCDEF1!", 1), ("Abcdefg1", 1), ("Ab1!", 1), ("abc", 3)],
)
def test_password_policy(pw, expected_count):
    assert len(password_failures(pw)) == expected_count


def test_admin_secret_and_lockout(monkeypatch):
    rate_limit.reset_all()
    monkeypatch.setattr(settings, "admin_secret", "s3cret-value")
    client = TestClient(make_app())
    assert client.get("/admin-only").status_code == 403
    assert client.get("/admin-only", headers={"X-Admin-Secret": "wrong"}).status_code == 403
    assert client.get("/admin-only", headers={"X-Admin-Secret": "s3cret-value"}).status_code == 200
    for _ in range(12):
        client.get("/admin-only", headers={"X-Admin-Secret": "wrong"})
    assert client.get("/admin-only", headers={"X-Admin-Secret": "wrong"}).status_code == 429


def test_admin_rejects_when_unconfigured(monkeypatch):
    rate_limit.reset_all()
    monkeypatch.setattr(settings, "admin_secret", "")
    assert TestClient(make_app()).get("/admin-only", headers={"X-Admin-Secret": ""}).status_code == 403


def test_client_ip_uses_rightmost_forwarded_entry():
    # a spoofed leftmost value must not win over what the proxy appended
    assert rate_limit.forwarded_client_ip("6.6.6.6, 203.0.113.9", "10.0.0.1") == "203.0.113.9"
    assert rate_limit.forwarded_client_ip(None, "10.0.0.1") == "10.0.0.1"
    assert rate_limit.forwarded_client_ip("", None) == "unknown"


def test_health_endpoint():
    from app.main import app

    assert TestClient(app).get("/health").json()["status"] == "ok"


# ---- outgoing hooks on an AsyncClient (Resend and Razorpay use one) -------------------
def test_async_client_hooks_log_and_redact_without_crashing(caplog):
    import asyncio
    import logging

    import httpx

    from app.core.http_logging import async_hooks_for

    def handler(request):
        return httpx.Response(200, json={"id": "order_1", "api_key": "SECRET-RESPONSE"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), event_hooks=async_hooks_for("razorpay")) as client:
            return await client.post("https://api.razorpay.com/v1/orders", json={"amount": 100, "token": "SECRET-REQUEST"},
                                     headers={"Authorization": "Basic abc"})

    with caplog.at_level(logging.INFO, logger="outgoing"):
        resp = asyncio.run(run())
    assert resp.json()["id"] == "order_1"  # body still readable after the hook consumed it
    text = " ".join(str(getattr(r, "data", "")) + r.getMessage() for r in caplog.records)
    assert "razorpay" in text and "SECRET-REQUEST" not in text and "SECRET-RESPONSE" not in text and "Basic abc" not in text


def test_token_issued_slightly_in_the_future_is_accepted(monkeypatch):
    """Regression: a freshly refreshed Supabase token had iat 0.4s ahead of the local clock and was rejected."""
    import time

    import jwt

    from app.core.config import settings
    from app.core.security import decode_token

    monkeypatch.setattr(settings, "supabase_jwt_secret", "legacy-secret-for-test-of-32-bytes-min!")
    now = int(time.time())
    claims = {"sub": "u1", "aud": "authenticated", "iss": settings.jwt_issuer, "exp": now + 3600, "iat": now + 5}
    token = jwt.encode(claims, settings.supabase_jwt_secret, algorithm="HS256")
    assert decode_token(token)["sub"] == "u1"
    claims["iat"] = now + 600  # a genuinely wrong clock is still rejected
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(jwt.encode(claims, settings.supabase_jwt_secret, algorithm="HS256"))


# ---- Sharan's email copy -------------------------------------------------------------------
def _book(n, pdf="https://cdn/x.pdf"):
    return {"type": "book", "title": "The Numbers Say So", "subtitle": f"Variant {n}", "pdf_url": pdf, "detail": ""}


def test_purchase_email_links_the_book_that_was_bought():
    from app.core.email_templates import purchase_email

    from app.core.email_templates import BOOK_SUBJECT, BOOK_SUBJECT_SEARCH

    subject, html = purchase_email("Asha Rao", [_book(4, "https://cdn/book-4.pdf")], "SGD 27.75")
    assert subject == BOOK_SUBJECT == "Important: Welcome to the World of NumberSaysSo - Your Book Is Ready"
    assert BOOK_SUBJECT_SEARCH in subject  # the phrase the checkout screen tells buyers to search for
    assert 'href="https://cdn/book-4.pdf"' in html and "Variant 4" in html and "Your copy is ready" in html and "?book=1" in html
    _, many = purchase_email("A", [_book(1, "https://cdn/1.pdf"), _book(2, "https://cdn/2.pdf")], "SGD 55.50")
    assert "https://cdn/1.pdf" in many and "https://cdn/2.pdf" in many and "Your copies are ready" in many


def test_plain_text_twin_keeps_links_readable():
    from app.core.email import html_to_text

    text = html_to_text('<p>Hi&nbsp;there</p><a href="https://cdn/x.pdf" style="a">Download: Book</a><br>bye')
    assert "Download: Book (https://cdn/x.pdf)" in text and "<" not in text


def test_purchase_email_never_sends_a_dead_download_button():
    from app.core.email_templates import purchase_email

    _, html = purchase_email("A", [_book(3, "")], "SGD 1")
    assert "Download:" not in html and "just reply to this email" in html


def test_session_only_order_gets_a_session_confirmation():
    from app.core.email_templates import purchase_email

    subject, html = purchase_email("Asha Rao", [{"type": "service", "title": "Chakra Reading", "detail": "12 Oct 2026, 2:00 PM SGT"}], "SGD 96.00")
    assert "session" in subject.lower() and "Chakra Reading" in html and "Namaste, Asha." in html and "Download" not in html


def test_birthday_email_uses_first_name_and_support_address():
    from app.core.email_templates import birthday_email

    subject, html = birthday_email("Asha Rao", "https://u/x")
    assert subject == "🎂 Happy Birthday, Asha - Your New Year Around the Sun Begins"
    assert "Namaste Asha," in html and "?book=1" in html and "support@my-lifechoices.com" in html and "yogi.sk7" not in html
    assert "https://u/x" in html


def test_every_email_shows_the_support_address():
    from app.core import email_templates as t

    pages = [t.otp_email("A", "123456", "signup")[1], t.welcome_email("A")[1], t.newsletter_email("S", "<p>x</p>", "https://u")[1],
             t.purchase_email("A", [_book(1)], "SGD 1")[1], t.followup_email("A", [], "https://u")[1]]
    assert all("support@my-lifechoices.com" in html and "yogi.sk7" not in html for html in pages)


def test_letters_escape_user_names():
    from app.core.email_templates import birthday_email

    _, html = birthday_email("<script>x</script>", "")
    assert "<script>" not in html


def test_course_email_links_the_zip_without_the_numerology_letter():
    from app.core.email_templates import purchase_email

    course = {"item_id": "course-ttc200", "type": "course", "title": "RYS TTC200", "subtitle": "tagline", "pdf_url": "https://cdn/c.zip", "detail": ""}
    _, html = purchase_email("Asha Rao", [course], "SGD 27.75")
    assert 'href="https://cdn/c.zip"' in html and "RYS TTC200 - course materials (ZIP, 3 books)" in html
    assert "Cosmic Blueprint" not in html and "Namaste, Asha." in html


def test_numerology_letter_is_kept_when_a_numbers_say_so_book_is_in_the_order():
    from app.core.email_templates import purchase_email

    course = {"item_id": "course-ttc200", "type": "course", "title": "RYS TTC200", "subtitle": "", "pdf_url": "https://cdn/c.zip", "detail": ""}
    book = {**_book(1, "https://cdn/1.pdf"), "item_id": "book-1"}
    _, html = purchase_email("A", [book, course], "SGD 55.50")
    assert "Cosmic Blueprint" in html and "https://cdn/1.pdf" in html and "https://cdn/c.zip" in html
    # the other books are not numerology books either
    other = {"item_id": "book-ayurveda", "type": "book", "title": "Ayurveda", "subtitle": "", "pdf_url": "https://cdn/a.pdf", "detail": ""}
    _, html = purchase_email("A", [other], "SGD 27.75")
    assert "Cosmic Blueprint" not in html and "https://cdn/a.pdf" in html
