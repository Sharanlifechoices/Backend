"""Encryption 1-9 stage 1: API map hidden in production, safety headers, signed Cloudinary uploads."""

from __future__ import annotations

import hashlib

from fastapi.testclient import TestClient

from app.core import cloudinary_sign
from app.core.config import settings
from app.core.rate_limit import reset_all
from app.main import app, create_app

SECRET = "test-admin-secret-hardening"


def test_safety_headers_on_every_response():
    r = TestClient(app).get("/health")
    assert r.json() == {"status": "ok"}  # no settings exposed
    for name in ("x-content-type-options", "x-frame-options", "referrer-policy", "permissions-policy"):
        assert name in r.headers
    assert r.headers["x-frame-options"] == "DENY"
    assert "strict-transport-security" not in r.headers  # HSTS only in production


def test_api_map_is_hidden_in_production(monkeypatch):
    monkeypatch.setattr(settings, "env", "production")
    c = TestClient(create_app())
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404
    assert "strict-transport-security" in c.get("/health").headers


def test_api_map_still_there_in_development():
    assert TestClient(app).get("/openapi.json").status_code == 200


def test_signature_matches_cloudinarys_documented_example():
    # Example from Cloudinary's docs: eager + public_id + timestamp signed with secret "abcd".
    params = {"eager": "w_400,h_300,c_pad|w_260,h_200,c_crop", "public_id": "sample_image", "timestamp": 1315060510}
    expected = hashlib.sha1(b"eager=w_400,h_300,c_pad|w_260,h_200,c_crop&public_id=sample_image&timestamp=1315060510abcd").hexdigest()
    assert cloudinary_sign.sign_params(params, "abcd") == expected == "bfd09f95f331f558cbd1320e67aa8d488770583e"


def test_upload_signature_needs_admin_and_keys(monkeypatch):
    reset_all()
    monkeypatch.setattr(settings, "admin_secret", SECRET)
    c = TestClient(app)
    assert c.post("/admin/uploads/signature").status_code == 403
    h = {"X-Admin-Secret": SECRET}
    assert c.post("/admin/uploads/signature", headers=h).json() == {"enabled": False}
    monkeypatch.setattr(settings, "cloudinary_api_key", "123")
    monkeypatch.setattr(settings, "cloudinary_api_secret", "shh")
    body = c.post("/admin/uploads/signature", headers=h).json()
    assert body["enabled"] and body["api_key"] == "123" and "shh" not in str(body)
    assert body["signature"] == cloudinary_sign.sign_params({"folder": body["folder"], "timestamp": body["timestamp"]}, "shh")
