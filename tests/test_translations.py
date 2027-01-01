"""Books and courses in Chinese, Japanese and Spanish: what is offered, what is delivered, how files get in."""

import re

import pytest
from urllib.parse import parse_qs, urlsplit

from app.core.config import settings
from app.modules.downloads import router as dl_router
from app.modules.downloads import storage as dl_storage
from app.modules.downloads import translations as tr
from tests.test_admin import H
from tests.test_admin import ctx as admin_ctx  # noqa: F401 (fixture)
from tests.test_orders import _bought_book_link, _path, ctx  # noqa: F401 (fixture)


@pytest.fixture
def signed(monkeypatch):
    calls = []

    async def fake_sign(file_ref, save_as=""):
        calls.append((file_ref, save_as))
        return "https://storage.example/signed"

    monkeypatch.setattr(dl_router, "signed_file_url", fake_sign)
    return calls


# ---- what counts as a translation ------------------------------------------------------
def test_newest_file_wins_and_strange_or_empty_files_are_ignored():
    rows = [{"name": n, "metadata": {"size": s}} for n, s in (
        ("book-1.zh.100-aa.pdf", 5), ("book-1.zh.200-bb.zip", 5), ("book-1.zh.300-cc.pdf", 0), ("book-1.fr.100-aa.pdf", 5),
        ("book-1.ja.100-aa.exe", 5), ("course-ttc200.es.99-a_-b.zip", 5))] + [{"name": ".emptyFolderPlaceholder", "metadata": None}]
    found = tr.newest(rows)
    assert set(found) == {("book-1", "zh"), ("course-ttc200", "es")}
    assert found[("book-1", "zh")].ref == "storage://products/translations/book-1.zh.200-bb.zip"


def test_saved_name_is_readable():
    assert tr.file_name("The Old Fart's Guide to Savings & Forex", "ja", "zip") == "The-Old-Farts-Guide-to-Savings-Forex-Japanese.zip"


# ---- the shop --------------------------------------------------------------------------
def test_catalog_lists_only_languages_that_really_exist(ctx, translations):
    translations.put("book-1.es.1-a.pdf")
    translations.put("book-1.zh.1-a.pdf")
    items = {i["id"]: i for i in ctx.get("/catalog").json()["items"]}
    assert items["book-1"]["languages"] == ["en", "zh", "es"] and "translations/" not in str(items)
    assert "languages" not in items["svc-n"]
    assert ctx.get("/catalog/book-1").json()["languages"] == ["en", "zh", "es"]


def test_shop_and_downloads_carry_on_in_english_when_storage_is_down(ctx, translations, signed):
    translations.down = True
    assert next(i for i in ctx.get("/catalog").json()["items"] if i["id"] == "book-1")["languages"] == ["en"]
    looks = len(translations.calls)
    ctx.get("/catalog")
    assert len(translations.calls) == looks  # it waits before asking again
    assert ctx.get(_path(_bought_book_link(ctx)), follow_redirects=False).status_code == 302


# ---- the buyer -------------------------------------------------------------------------
def test_buyer_picks_a_language_and_gets_that_file(ctx, translations, signed):
    link = _path(_bought_book_link(ctx))
    translations.put("book-1.zh.1-a.zip")  # added after the purchase: the same link reaches it
    page = ctx.get(link, follow_redirects=False)
    assert page.status_code == 200 and "简体中文" in page.text and "English" in page.text and "日本語" not in page.text
    assert signed == [] and "storage://" not in page.text

    zh = ctx.get(link + "&lang=zh", follow_redirects=False)
    en = ctx.get(link + "&lang=en", follow_redirects=False)
    assert zh.status_code == en.status_code == 302
    assert signed[0][0] == "storage://products/translations/book-1.zh.1-a.zip" and signed[0][1].endswith("-Chinese.zip")
    assert signed[1] == ("https://secret/1.pdf", "")


def test_buttons_on_the_language_page_work(ctx, translations, signed):
    from html.parser import HTMLParser
    translations.put("book-1.ja.1-a.pdf")
    hrefs = []

    class Links(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == "a":
                hrefs.append(dict(attrs)["href"])

    Links().feed(ctx.get(_path(_bought_book_link(ctx)), follow_redirects=False).text)
    assert [parse_qs(urlsplit(h).query)["lang"] for h in hrefs] == [["en"], ["ja"]]
    assert [ctx.get(h, follow_redirects=False).status_code for h in hrefs] == [302, 302]


@pytest.mark.parametrize("ui,main,rest", [("ja", "ja", ["en", "zh"]), ("en", "en", ["zh", "ja"]), ("es", "en", ["zh", "ja"])])
def test_the_buyers_own_language_comes_first_and_english_when_it_is_missing(ctx, translations, signed, ui, main, rest):
    translations.put("book-1.zh.1-a.pdf")
    translations.put("book-1.ja.1-a.pdf")
    page = ctx.get(_path(_bought_book_link(ctx)) + ("" if ui == "en" else f"&ui={ui}"), follow_redirects=False).text
    links = re.findall(r'class="(b l|o)"[^>]*href="[^"]*lang=(\w\w)', page)
    assert links == [("b l", main), *(("o", c) for c in rest)]
    assert ("en inglés" in page) == (ui == "es")


def test_missing_language_is_refused_not_swapped_for_english(ctx, translations, signed):
    link = _path(_bought_book_link(ctx))
    assert ctx.get(link + "&lang=ja", follow_redirects=False).status_code == 404
    assert ctx.get(link + "&lang=xx", follow_redirects=False).status_code == 422
    assert signed == []


def test_a_language_does_not_open_a_door_for_unpaid_or_altered_links(ctx, translations, signed, orders_repo):
    translations.put("book-1.zh.1-a.pdf")
    link = _path(_bought_book_link(ctx))
    assert ctx.get(link.replace("sig=", "sig=0") + "&lang=zh", follow_redirects=False).status_code == 403
    orders_repo.orders[0]["status"] = "failed"
    assert ctx.get(link + "&lang=zh", follow_redirects=False).status_code == 403
    assert ctx.get(link, follow_redirects=False).status_code == 403
    assert signed == []


def test_translated_file_is_signed_under_its_own_name(monkeypatch):
    import asyncio
    import httpx
    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    real = httpx.AsyncClient
    answer = httpx.MockTransport(lambda req: httpx.Response(200, json={"signedURL": "/object/sign/products/x?token=t"}))
    monkeypatch.setattr(dl_storage.httpx, "AsyncClient", lambda **kw: real(transport=answer, **kw))
    url = asyncio.run(dl_storage.signed_file_url("storage://products/x", "Book-Chinese.zip"))
    assert url == "https://proj.supabase.co/storage/v1/object/sign/products/x?token=t&download=Book-Chinese.zip"


# ---- the admin -------------------------------------------------------------------------
def test_admin_sees_every_book_and_its_languages(admin_ctx, translations):
    translations.put("book-1.zh.86400-a.pdf", 42)
    items = {i["id"]: i for i in admin_ctx.get("/admin/translations", headers=H).json()["items"]}
    assert set(items) == {"book-1", "book-2", "course-x"}
    assert items["book-1"]["files"] == {"zh": {"uploaded_at": "1970-01-02T00:00:00+00:00", "size": 42}} and items["book-2"]["files"] == {}
    translations.down = True
    assert admin_ctx.get("/admin/translations", headers=H).status_code == 502


def test_upload_address_is_for_a_new_file_in_the_private_bucket(admin_ctx, translations, monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://proj.supabase.co")
    body = {"item_id": "book-1", "lang": "zh", "ext": "zip"}
    url = admin_ctx.post("/admin/translations/upload-url", headers=H, json=body).json()["upload_url"]
    assert url.startswith("https://proj.supabase.co/storage/v1/object/upload/sign/products/translations/book-1.zh.")
    assert tr._NAME.match(url.split("?")[0].rsplit("/", 1)[-1])  # the name we hand out is one we recognise later
    translations.public = True
    assert admin_ctx.post("/admin/translations/upload-url", headers=H, json=body).status_code == 409


@pytest.mark.parametrize("change,code", [({"item_id": "nope"}, 404), ({"lang": "en"}, 422), ({"lang": "fr"}, 422), ({"ext": "exe"}, 422)])
def test_upload_address_refuses_anything_else(admin_ctx, change, code):
    body = {"item_id": "book-1", "lang": "zh", "ext": "pdf", **change}
    assert admin_ctx.post("/admin/translations/upload-url", headers=H, json=body).status_code == code


def test_withdrawing_takes_every_version_away_but_deletes_nothing(admin_ctx, translations):
    for name in ("book-1.zh.1-a.pdf", "book-1.zh.2-b.pdf", "book-1.ja.1-a.pdf"):
        translations.put(name)
    assert admin_ctx.delete("/admin/translations/book-1/zh", headers=H).status_code == 204
    assert list(translations.bucket) == ["book-1.ja.1-a.pdf"] and set(translations.for_item("book-1")) == {"ja"}
    moves = [c[2]["destinationKey"] for c in translations.calls if c[1] == "/object/move"]
    assert moves == ["translations-withdrawn/book-1.zh.1-a.pdf", "translations-withdrawn/book-1.zh.2-b.pdf"]
    assert admin_ctx.delete("/admin/translations/book-1/zh", headers=H).status_code == 404
