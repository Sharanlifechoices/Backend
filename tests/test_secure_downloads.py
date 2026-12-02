from app.core.config import settings
from app.tools import secure_downloads as sd


def test_plan_moves_cloudinary_relinks_bucket_files_and_keeps_private_ones(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    rows = [
        {"id": "book-1", "type": "book", "pdf_url": "https://res.cloudinary.com/x/raw/upload/v1/site/books/pdf/book-1-sun.pdf"},
        {"id": "course-a", "type": "course", "pdf_url": "https://proj.supabase.co/storage/v1/object/public/products/abc/A.zip"},
        {"id": "book-2", "type": "book", "pdf_url": "storage://products/def/B.pdf"},
        {"id": "book-x", "type": "book", "pdf_url": ""},
    ]
    steps = {s["id"]: s for s in sd.plan(rows)}
    assert steps["book-1"]["action"] == "copy"
    assert steps["course-a"] == {**rows[1], "action": "relink", "new": "storage://products/abc/A.zip"}
    assert steps["book-2"]["action"] == "keep" and "book-x" not in steps


def test_migration_keeps_old_values_for_undo():
    sql = sd.build_migration([{"id": "book-1", "pdf_url": "https://old/it's.pdf", "new": "storage://products/p/b.pdf"}])
    assert "-- was: https://old/it's.pdf" in sql
    assert "update public.catalog_items set pdf_url = 'storage://products/p/b.pdf' where id = 'book-1';" in sql


def test_error_pages_are_never_saved_as_books():
    assert sd.looks_like_file(b"%PDF-1.7...", "a.pdf") and not sd.looks_like_file(b"<html>", "a.pdf")
    assert sd.looks_like_file(b"PK\x03\x04", "a.zip") and not sd.looks_like_file(b"%PDF", "a.zip")
    assert sd.file_name_of("https://x/raw/upload/v1/site/books/pdf/book-1%20sun.pdf") == "book-1-sun.pdf"


def _fake_supabase(monkeypatch, rows, fail_upload=False):
    import json

    import httpx

    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    monkeypatch.setattr(settings, "supabase_service_role_key", "srk")
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.host, req.url.path))
        if req.url.host == "res.cloudinary.com":
            return httpx.Response(200, content=b"%PDF-1.7 book")
        if req.url.path == "/rest/v1/catalog_items" and req.method == "GET":
            return httpx.Response(200, json=rows)
        if req.url.path.startswith("/storage/v1/object/products/"):
            return httpx.Response(500 if fail_upload else 200, json={})
        if req.method == "PATCH":
            calls[-1] = (*calls[-1], json.loads(req.content)["pdf_url"], req.url.params["id"])
            return httpx.Response(204)
        if req.url.path == "/storage/v1/bucket/products":
            return httpx.Response(200, json={})
        return httpx.Response(404)

    real = httpx.Client
    monkeypatch.setattr(sd.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    return calls


ROWS = [
    {"id": "book-1", "type": "book", "pdf_url": "https://res.cloudinary.com/x/raw/upload/v1/site/books/pdf/book-1-sun.pdf"},
    {"id": "course-a", "type": "course", "pdf_url": "https://proj.supabase.co/storage/v1/object/public/products/abc/A.zip"},
    {"id": "book-2", "type": "book", "pdf_url": "storage://products/def/B.pdf"},
]


def test_secure_all_copies_relinks_and_then_locks_the_bucket(monkeypatch):
    calls = _fake_supabase(monkeypatch, ROWS)
    report = sd.secure_all()
    assert report["moved"] == ["book-1", "course-a"] and report["already_private"] == ["book-2"]
    assert report["failed"] == [] and report["bucket_private"] is True
    patches = [c for c in calls if c[0] == "PATCH"]
    assert patches[0][3].startswith("storage://products/") and patches[0][3].endswith("/book-1-sun.pdf")
    assert patches[1][3] == "storage://products/abc/A.zip"
    assert calls[-1][:3] == ("PUT", "proj.supabase.co", "/storage/v1/bucket/products")


def test_bucket_stays_public_if_any_file_failed_to_move(monkeypatch):
    calls = _fake_supabase(monkeypatch, ROWS, fail_upload=True)
    report = sd.secure_all()
    assert [f["id"] for f in report["failed"]] == ["book-1"] and report["bucket_private"] is False
    assert not any(c[0] == "PUT" for c in calls)
    assert [c[4] for c in calls if c[0] == "PATCH"] == ["eq.course-a"]  # book-1 keeps its old, working link
