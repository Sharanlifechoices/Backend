"""Customers read emails, receipts and the small backend pages in the language they shop in."""

from __future__ import annotations

import re
from datetime import date

import pytest

from app.core import email_templates as mails
from app.core import languages
from app.core.languages import known_lang, nice_date, remember_lang, site_url, stored_lang
from app.core.translations import TEXTS
from app.modules.orders.service import _detail, build_receipt
from tests.test_auth import ctx as auth_ctx  # noqa: F401 (fixture)
from tests.test_enquiries import FORM, c as enquiries  # noqa: F401 (fixture)
from tests.test_jobs import env, order, run  # noqa: F401 (fixture)
from tests.test_orders import _path, ctx, fill_cart, verify  # noqa: F401 (fixture)

OTHERS = ("zh", "ja", "es")
BOOK = {"item_id": "book-1", "type": "book", "title": "The Numbers Say So", "subtitle": "Idealistic Innovator", "pdf_url": "http://x/1"}
LOVE = {"item_id": "book-love", "type": "book", "title": "The Old Fart's Guide to Love by Numbers", "subtitle": "", "pdf_url": "http://x/2"}
COURSE = {"item_id": "course-tantra", "type": "course", "title": "Tantra", "pdf_url": ""}
SESSION = {"item_id": "svc-numerology", "type": "service", "title": "Numerology Session", "detail": ""}
ENQUIRY = {"name": "", "email": "a@b.c", "guests": 2, "room": "twin", "message": "hi", "phone": "1", "country": "SG", "preferred_dates": "May"}


def every_email(lang):
    order = {"id": "abcd1234", "paid_at": "2027-01-05T00:00:00Z", "razorpay_payment_id": "pay_1", "total_minor": 100, "currency": "SGD"}
    receipt = build_receipt(order, [{**BOOK, "price_minor": 100}], lang)
    yield from (mails.otp_email("", "123456", p, lang) for p in ("signup", "reset"))
    yield mails.welcome_email("", lang)
    yield from (mails.purchase_email("", items, "SGD 1.00", r, lang)
                for items in ([BOOK], [BOOK, LOVE], [LOVE], [COURSE, LOVE], [COURSE], [SESSION], [SESSION, SESSION]) for r in (receipt, None))
    yield mails.followup_email("there", [], "http://u", lang)
    yield mails.birthday_email("", "http://u", lang)
    yield from (mails.reading_book_email("friend", n, "http://u", lang) for n in range(1, 10))
    yield from (mails.retreat_ack_email({**ENQUIRY, "marketing_consent": m}, lang) for m in (True, False))


@pytest.mark.parametrize("lang", OTHERS)
def test_every_sentence_of_every_customer_email_is_translated(lang, monkeypatch):
    missing = set()

    class Recorder(dict):
        def get(self, key, default=None):
            if key and lang not in TEXTS.get(key, {}):
                missing.add(key)
            return TEXTS.get(key, default)

    monkeypatch.setattr(languages, "TEXTS", Recorder())
    for subject, html in every_email(lang):
        assert "{" not in subject + re.sub(r"<[^>]*>", "", html)  # every placeholder was filled
        assert f'<html lang="{languages.HTML_LANG[lang]}">' in html
    assert not missing


def test_translations_keep_placeholders_bold_and_house_style():
    for english, texts in TEXTS.items():
        assert set(texts) == set(OTHERS), english
        for text in texts.values():
            assert sorted(re.findall(r"\{\w+\}", text)) == sorted(re.findall(r"\{\w+\}", english)), english
            assert text.count("**") == english.count("**") and text.count("\n") == english.count("\n"), english
            assert "—" not in text and "–" not in text, english


@pytest.mark.parametrize("lang", ("en", *OTHERS))
@pytest.mark.parametrize("items", ([BOOK], [LOVE], [LOVE, BOOK], [COURSE]))
def test_the_search_hint_is_really_in_the_subject(lang, items):
    assert mails.subject_search(items, lang) in mails.purchase_email("Ann", items, "x", lang=lang)[0]


def test_odd_languages_are_english_and_english_is_not_stored():
    assert [known_lang(v) for v in ("zh", "fr", "", None, 7, ["zh"])] == ["zh", "en", "en", "en", "en", "en"]
    assert remember_lang({"channel": "google"}, "en") == {"channel": "google"}
    assert remember_lang({}, "ja") == {"attribution": {"lang": "ja"}}
    assert [stored_lang(r) for r in ({"attribution": {"lang": "ja"}}, {"attribution": None}, {}, None)] == ["ja", "en", "en", "en"]
    assert site_url("es", "/profile").endswith("/es/profile") and not site_url("en").endswith("/en")


def test_dates_and_session_times_read_naturally():
    day = date(2027, 1, 5)
    assert [nice_date(day, l) for l in ("en", *OTHERS)] == ["Tue 05 Jan 2027", "2027年1月5日（周二）", "2027年1月5日（火）", "mar 5 ene 2027"]
    item = {"preferred_date": "2027-01-05", "preferred_time": "1:00 AM"}
    assert _detail(item, "Europe/London") == "Tue 05 Jan 2027, 1:00 AM Singapore time - your time: Mon 04 Jan 2027, 5:00 PM in London (to be confirmed)"
    assert _detail(item, "Europe/Madrid", "es") == "mar 5 ene 2027, 1:00 AM, hora de Singapur - tu hora: lun 4 ene 2027, 6:00 PM en Madrid (por confirmar)"


# ---- the whole way through ---------------------------------------------------------------
@pytest.mark.parametrize("lang, greeting", (("zh", "您"), ("ja", "ありがとうございます"), ("es", "Gracias")))
def test_an_order_is_answered_in_the_buyers_language(ctx, lang, greeting):
    fill_cart(ctx, {"item_id": "book-1"})
    paid = verify(ctx, ctx.post("/checkout", json={"lang": lang}).json()).json()
    mail = ctx.sent[0]
    assert ctx.repo.orders[0]["attribution"]["lang"] == lang
    assert paid["confirmation_email"]["search_for"] in mail["subject"]
    assert f"/{lang}/?book=1" in mail["html"] and f"ui={lang}" in mail["html"]
    assert TEXTS["Your receipt"][lang] in mail["html"] and "Your receipt" not in mail["html"]
    link = _path(paid["items"][0]["pdf_url"])
    page = ctx.get(link.replace("sig=", "sig=0"))
    assert page.status_code == 403 and TEXTS["This download link is not valid"][lang] in page.text and f"/{lang}/profile" in page.text


def test_an_unknown_language_never_stops_a_payment(ctx):
    fill_cart(ctx, {"item_id": "book-1"})
    verify(ctx, ctx.post("/checkout", json={"lang": {"odd": 1}}).json())
    assert ctx.sent[0]["subject"] == mails.BOOK_SUBJECT and "lang" not in (ctx.repo.orders[0].get("attribution") or {})


def test_sign_up_codes_and_welcome_follow_the_page(auth_ctx, monkeypatch):
    from app.modules.auth import router as auth
    client, *_, codes = auth_ctx
    sent, real = [], auth.send_email

    async def spy(**kw):
        sent.append(kw)
        return await real(**kw)

    monkeypatch.setattr(auth, "send_email", spy)
    body = {"email": "yuki@x.com", "password": "Abcdef1!", "full_name": "山田 花子", "dob": "1990-01-01", "lang": "ja"}
    assert client.post("/auth/signup", json=body).status_code == 202
    assert client.post("/auth/verify-otp", json={"email": "yuki@x.com", "code": codes[-1], "lang": "ja"}).status_code == 200
    assert [m["subject"] for m in sent] == [f"認証コード：{codes[-1]}", "My LifeChoices へようこそ"]
    assert "山田 花子さん" in sent[0]["html"]


def test_retreat_guest_reads_their_language_and_the_team_reads_english(enquiries):
    client, sent = enquiries, enquiries.sent
    assert client.post("/retreat-enquiries", json={**FORM, "lang": "es"}).status_code == 201
    assert sent[0]["subject"] == "Hemos recibido tu consulta sobre el retiro" and "Habitación compartida" in sent[0]["html"]
    assert sent[1]["subject"].startswith("New retreat enquiry") and "Website language: Spanish" in sent[1]["html"]


def test_follow_up_and_birthday_use_the_stored_language(env):
    repo, log, sent, supp = env
    repo.orders = [{**order("o7", 7), "attribution": {"lang": "zh"}}]
    repo.birthdays[(10, 11)] = [{"user_id": "u", "full_name": "Ana", "email": "ana@x.com", "attribution": {"lang": "es"}}]
    run(repo, log, supp)
    assert {m["subject"] for m in sent} == {TEXTS["How has your Blueprint been speaking to you?"]["zh"],
                                           "🎂 Feliz cumpleaños, Ana - Comienza tu nuevo año alrededor del Sol"}
    assert all("&amp;lang=" in m["html"] for m in sent)


def test_unsubscribe_page_in_the_readers_language(ctx):
    from app.core.unsubscribe import unsubscribe_url
    page = ctx.get(_path(unsubscribe_url("a@b.c", "ja")))
    assert page.status_code == 200 and "配信を停止しますか？" in page.text and "&amp;lang=ja" in page.text
