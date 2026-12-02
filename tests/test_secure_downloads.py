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
