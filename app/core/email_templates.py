"""Branded HTML email templates. All user-supplied values are HTML-escaped.

Customer emails take `lang` (en, zh, ja, es). The English written here is the source: each text goes through `tr`, and
its translations sit in `translations.py` under the exact English. Change a sentence here and its entry there together
(tests/test_languages.py fails if one is missing). Team and admin emails stay in English."""

from __future__ import annotations

import re
from functools import partial
from html import escape

from app.core.config import settings
from app.core.languages import HTML_LANG, site_url, stored_lang, tr
from app.modules.catalog.types import is_deliverable
from app.modules.downloads.links import EMAIL_LINK_DAYS as DOWNLOAD_LINK_DAYS

_GOLD = "#d4a853"
_BG = "#050510"
_CARD = "#0f0f2d"
SITE_LABEL = "www.my-lifechoices.com"
CONTACT_EMAIL = "support@my-lifechoices.com"  # the one support address used in every email
BOOK_SUBJECT = "Important: Welcome to the World of NumberSaysSo - Your Book Is Ready"
BOOK_SUBJECT_SEARCH = "Welcome to the World of NumberSaysSo"  # what the checkout screen tells buyers to search for
LOVE_BOOK_SUBJECT = "Your copy of The Old Fart's Guide to Love by Numbers is ready"


def _layout(title: str, body_html: str, footer_html: str = "", support: bool = True, lang: str = "en") -> str:
    t = partial(tr, lang)
    thanks = escape(t("With gratitude, Sharan Babaji & team"))
    if support:
        footer_html = (footer_html or thanks) + (
            f'<br>{escape(t("Need help?"))} <a style="color:{_GOLD}" href="mailto:{CONTACT_EMAIL}">{CONTACT_EMAIL}</a>'
        )
    title_row = (
        f'<tr><td style="font-size:20px;font-weight:bold;padding-bottom:12px">{escape(title)}</td></tr>' if title else ""
    )
    return f"""<!doctype html><html lang="{HTML_LANG[lang]}"><body style="margin:0;background:{_BG};font-family:Arial,Helvetica,sans-serif;color:#f8f7ff">
<table width="100%" cellpadding="0" cellspacing="0" style="background:{_BG};padding:24px 12px"><tr><td align="center">
<table width="560" cellpadding="0" cellspacing="0" style="max-width:560px;width:100%;background:{_CARD};border-radius:16px;padding:32px">
<tr><td style="text-align:center;font-size:22px;color:{_GOLD};letter-spacing:1px;padding-bottom:12px">My LifeChoices</td></tr>
{title_row}
<tr><td style="font-size:15px;line-height:1.6;color:#d8d6ea">{body_html}</td></tr>
<tr><td style="font-size:12px;color:#8a87a6;padding-top:24px;border-top:1px solid #23234d">{footer_html or thanks}</td></tr>
</table></td></tr></table></body></html>"""


def _button(label: str, url: str) -> str:
    """A table-based button: stays one solid shape when a long label wraps (inline links break in Gmail/Outlook)."""
    return (
        '<table role="presentation" align="center" cellpadding="0" cellspacing="0" style="margin:22px auto;max-width:100%"><tr>'
        f'<td align="center" bgcolor="{_GOLD}" style="background:{_GOLD};border-radius:12px">'
        f'<a href="{escape(url, quote=True)}" style="display:block;padding:14px 22px;color:#1a1204;font-size:15px;'
        f'line-height:1.4;font-weight:bold;text-align:center;text-decoration:none">{escape(label)}</a>'
        "</td></tr></table>"
    )


def otp_email(name: str, code: str, purpose: str, lang: str = "en") -> tuple[str, str]:
    t = partial(tr, lang)
    use = "Use this code to verify your email:" if purpose == "signup" else "Use this code to reset your password:"
    minutes = settings.otp_ttl_seconds // 60
    body = (
        f"<p>{escape(t('Hi {name},', name=polite(name or 'there', lang)))}</p><p>{escape(t(use))}</p>"
        f'<p style="text-align:center;font-size:34px;letter-spacing:8px;font-weight:bold;color:{_GOLD}">{escape(code)}</p>'
        f"<p>{escape(t('It expires in {minutes} minutes. If you did not request it, you can ignore this email.', minutes=minutes))}</p>"
    )
    return t("Your verification code: {code}", code=code), _layout(t("Your one-time code"), body, lang=lang)


def admin_code_email(name: str, code: str, ip: str) -> tuple[str, str]:
    body = (
        f"<p>Hi {escape(name or 'there')},</p><p>Use this code to finish signing in to the My LifeChoices admin panel:</p>"
        f'<p style="text-align:center;font-size:34px;letter-spacing:8px;font-weight:bold;color:{_GOLD}">{escape(code)}</p>'
        f"<p>It expires in 10 minutes. The request came from internet address {escape(ip)}.</p>"
        "<p><strong>If this was not you</strong>, someone knows your website password. Do not share this code; "
        "change your password on the website straight away.</p>"
    )
    return f"Your admin sign-in code: {code}", _layout("Admin sign-in code", body)


def welcome_email(name: str, lang: str = "en") -> tuple[str, str]:
    t = partial(tr, lang)
    body = (
        f"<p>{escape(t('Welcome, {name}!', name=polite(name or 'friend', lang)))}</p><p>"
        + escape(t("Your account is ready. Explore books, sessions and retreats with Sharan Babaji whenever you like."))
        + "</p>" + _button(t("Visit the site"), site_url(lang))
    )
    return t("Welcome to My LifeChoices"), _layout(t("Welcome"), body, lang=lang)


def _bold(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)


def _letter(*paragraphs: str) -> str:
    """Paragraphs of plain letter text (escaped here); **bold** and newlines are allowed."""
    return "".join("<p>" + _bold(escape(t)).replace("\n", "<br>") + "</p>" for t in paragraphs)


def booking_url(lang: str = "en") -> str:
    """Opens the booking window on the site (signed-out visitors are sent to sign in first)."""
    return site_url(lang, "/?book=1")


def polite(name: str, lang: str) -> str:
    """The name as it is used in a greeting: Japanese adds さん; our own stand-ins for "no name" are translated."""
    if name in ("friend", "there"):
        return tr(lang, name)
    return f"{name}さん" if lang == "ja" else name


def first_name(name: str, lang: str = "en") -> str:
    return polite((name or "").strip().split()[0] if (name or "").strip() else "friend", lang)


def _contact_lines(lang: str) -> str:
    return (
        f'<a style="color:{_GOLD}" href="{escape(site_url(lang), quote=True)}">{escape(SITE_LABEL)}</a><br>'
        f"✉️ {escape(CONTACT_EMAIL)}</p>"
    )


def _signature(lang: str = "en", closing: str = "With warmth and light,") -> str:
    return (
        _letter(tr(lang, "Keep your vibration high. Stay aligned with your Dharma. And remember -\n**Numbers Say So.**"))
        + f"<p>{escape(tr(lang, closing))}<br><strong>Sharan Ji Baba</strong><br>🌐 " + _contact_lines(lang)
    )


def book_label(item: dict, lang: str = "en") -> str:
    title = tr(lang, item["title"])
    if item.get("type") == "course":  # a course's subtitle is a tagline; say what the download is instead
        return tr(lang, "{title} - course materials (ZIP, 3 books)", title=title)
    return f"{title} - {tr(lang, item['subtitle'])}" if item.get("subtitle") else title


_NUMEROLOGY_BOOK_ID = re.compile(r"^book-\d$")
_LOVE_BOOK_ID = "book-love"


def _is_numerology_book(item: dict) -> bool:
    """The Cosmic Blueprint letter is written for the nine Numbers Say So books only.
    A line without an item_id is treated as one of them (the original behaviour)."""
    item_id = item.get("item_id")
    return item.get("type") == "book" and (item_id is None or bool(_NUMEROLOGY_BOOK_ID.match(item_id)))


def _is_love_book(item: dict) -> bool:
    return item.get("type") == "book" and item.get("item_id") == _LOVE_BOOK_ID


def subject_search(items: list[dict], lang: str = "en") -> str:
    """Words that are in the subject of this order's email, for the checkout screen's "can't find it?" hint."""
    books = [i for i in items if is_deliverable(i.get("type", ""))]
    if len(books) == 1 and _is_love_book(books[0]):
        return tr(lang, "Love by Numbers")
    return tr(lang, BOOK_SUBJECT_SEARCH)


def receipt_html(receipt: dict, lang: str = "en") -> str:
    """The receipt block at the end of the order email: number, date, payment reference, each item and the total."""
    t = partial(tr, lang)
    muted = "color:#8a87a6"
    rows = "".join(
        f'<tr><td style="padding:4px 0">{escape(t(title))}</td><td style="padding:4px 0;text-align:right;white-space:nowrap">{escape(price)}</td></tr>'
        for title, price in receipt.get("lines", [])
    )
    meta = [("Receipt number", receipt.get("number", "")), ("Date paid", receipt.get("date", "")), ("Payment reference", receipt.get("payment_ref", ""))]
    meta_html = "".join(f'<tr><td style="padding:2px 0;{muted}">{escape(t(k))}</td><td style="padding:2px 0;text-align:right">{escape(v)}</td></tr>' for k, v in meta if v)
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:24px;border-top:1px solid #23234d;'
        'padding-top:12px;font-size:13px;color:#d8d6ea">'
        f'<tr><td colspan="2" style="padding:0 0 6px;font-weight:bold;color:#f8f7ff">{escape(t("Your receipt"))}</td></tr>{meta_html}'
        f'<tr><td colspan="2" style="padding:6px 0 0"></td></tr>{rows}'
        f'<tr><td style="padding:6px 0;border-top:1px solid #23234d;font-weight:bold">{escape(t("Total paid"))}</td>'
        f'<td style="padding:6px 0;border-top:1px solid #23234d;text-align:right;font-weight:bold;white-space:nowrap">{escape(receipt.get("total", ""))}</td></tr>'
        f'<tr><td colspan="2" style="padding:6px 0 0;font-size:11px;{muted}">My LifeChoices · {escape(SITE_LABEL)}. {escape(t("Please keep this email as your receipt."))}</td></tr>'
        "</table>"
    )


def purchase_email(name: str, items: list[dict], total_label: str, receipt: dict | None = None, lang: str = "en",
                   ask_mira: str = "") -> tuple[str, str]:
    """Order confirmation in Sharan's voice. Books and courses get that item's own download link; the numerology
    onboarding letter is only used when a Numbers Say So book is in the order."""
    t = partial(tr, lang)
    books = [i for i in items if is_deliverable(i.get("type", ""))]
    sessions = [i for i in items if not is_deliverable(i.get("type", ""))]
    session_html = ""
    if sessions:
        rows = "".join(
            f"<li>{escape(t(i['title']))}"
            + (f' <span style="color:#8a87a6">({escape(i["detail"])})</span>' if i.get("detail") else "")
            + "</li>"
            for i in sessions
        )
        session_html = (
            f"<p>{escape(t('Your session requests:' if len(sessions) > 1 else 'Your session request:'))}</p><ul>{rows}</ul>"
            f"<p>{escape(t('My team will confirm your slot with you personally.'))}</p>"
        )
        if ask_mira:
            session_html += (
                f"<p>{escape(t('A question about your booking?'))} "
                f'<a href="{escape(ask_mira)}">{escape(t("Ask Mira, my assistant, on WhatsApp"))}</a>. '
                f"{escape(t('She knows your booking by the phone number you gave us, and can move it to another open time.'))}</p>"
            )
    paid = receipt_html(receipt, lang) if receipt else f'<p style="font-size:12px;color:#8a87a6">{escape(t("Paid: {total}", total=total_label))}</p>'

    if not books:
        body = (
            _letter(t("Namaste, {name}.", name=first_name(name, lang)),
                    t("Thank you - your payment is received and your session is on its way to being confirmed."))
            + session_html
            + _signature(lang)
            + paid
        )
        return t("Your session request is received"), _layout("", body, support=False, lang=lang)

    many = len(books) > 1
    numerology = any(_is_numerology_book(b) for b in books)
    links = ""
    for b in books:
        if b.get("pdf_url"):
            links += _button(t("Download: {title}", title=book_label(b, lang)), b["pdf_url"])
        else:  # misconfigured catalog row: never send a dead button, ask them to write in
            links += f"<p><strong>{escape(book_label(b, lang))}</strong>{escape(t(' - your link is being prepared, just reply to this email.'))}</p>"
    if any(b.get("pdf_url") for b in books):
        works = (
            "For your security, these links work for {days} days. After that, sign in at {site} (or create an account with this same email address) and open My purchases on your profile for a fresh one."
            if many else
            "For your security, this link works for {days} days. After that, sign in at {site} (or create an account with this same email address) and open My purchases on your profile for a fresh one."
        )
        links += f'<p style="font-size:12px;color:#8a87a6">{escape(t(works, days=DOWNLOAD_LINK_DAYS, site=SITE_LABEL))}</p>'
    ready = t(
        "**Your copies are ready -** here are your one-time, non-editable download links. They're yours alone, so save them somewhere safe once you've claimed them:"
        if many
        else "**Your copy is ready -** here's your one-time, non-editable download link. It's yours alone, so save it somewhere safe once you've claimed it:"
    )
    if not numerology:
        # Solo purchase of the Love by Numbers book gets its own warm, specific letter.
        # A mixed cart (this book plus others) falls through to the generic letter below,
        # since the step-by-step instructions only make sense standing alone.
        if len(books) == 1 and _is_love_book(books[0]):
            body = (
                _letter(
                    t("Dear {name},", name=first_name(name, lang)),
                    t("Thank you, from the bottom of my old heart. Your copy of The Old Fart's Guide to Love by Numbers is ready "
                    "and waiting for you."),
                    t("Whether you have been together five years or fifty, this little book is here to help the two of you speak "
                    "more kindly, understand each other's ways, laugh a little more, and always make up before bedtime."),
                    t("**Your copy is ready -** here's your one-time, non-editable download link. It's yours alone, so save it "
                    "somewhere safe once you've claimed it. (Your book and its little Book Guide are both inside.)"))
                + links
                + _letter(
                    t("**Your first evening, in four easy steps**\n"
                    "1. Put the kettle on. This is important.\n"
                    "2. Add up the digits of your birth date until one number is left. That is your Number. Do the same for "
                    "your partner.\n"
                    "3. Read your love language in Chapter 3, then your partner's. Read theirs twice.\n"
                    "4. Find your pair in Chapter 4, and agree on your safe word. We suggest \"Pineapple\"."),
                    t("You will meet Jack and Jill along the way. Yes, those two. They are still together, they still go up that "
                    "hill every morning, and these days they take the lift."),
                    t("**Want the whole picture?** The book gives you the language. A personal Compatibility Matrix reading gives "
                    "you the whole conversation: both of your full matrices, your Together matrix, and remedies chosen just for "
                    "the two of you."))
                + f'<p><a style="color:{_GOLD}" href="{escape(booking_url(lang), quote=True)}">{escape(t("Book your reading"))}</a></p>'
                + _letter(t("P.S. If you are reading this together, go and make your partner a cup of tea. Chapter 3 will explain why."))
                + session_html
                + _signature(lang, "With love, laughter and reading glasses,")
                + paid
            )
            return t(LOVE_BOOK_SUBJECT), _layout("", body, support=False, lang=lang)
        body = (
            _letter(
                t("Namaste, {name}.", name=first_name(name, lang)),
                t("Thank you - your payment is received and your download is ready."),
                ready)
            + links
            + _letter(t("Take your time with it. If anything doesn't open, just reply to this email and we'll sort it out."))
            + session_html
            + _signature(lang)
            + paid
        )
        return t(BOOK_SUBJECT), _layout("", body, support=False, lang=lang)
    body = (
        _letter(
            t("Namaste, and welcome."),
            t("You just did more than buy a book. You stepped into your Cosmic Blueprint.\n"
            "I'm Sharan Ji Baba. For half a lifetime, I've dived into the deep end of Vedic, Chinese, and Egyptian energy sciences, "
            "astrology, and yogic practice - so you don't have to drown in the shallow end of life's confusion."),
            t("What you're holding is your blueprint and your stepping stones. Woven through it is something more: the Chronicle of "
            "Suryaloka - the story behind the numbers, of a King and Queen who were also a Sun and a Moon, and seven children who "
            "became seven planets. Read it as guidance. Read it as myth. Either way, it's here to show you what the numbers have been "
            "trying to tell you all along."),
            ready)
        + links
        + _letter(
            t("I firmly believe foreknowledge is power. If you know what's coming, you can meet it differently. So take your time, "
            "sit with what resonates, and let the rest go."),
            t("And if this book leaves you wanting more -\n"
            "A personal reading decodes your specific 9-year cycles, so you catch the pitfalls and negotiate success."),
            t("If that calls to you, you're always welcome to book a session, whenever it feels right."))
        # a text link, not a second big button: one clear action (the download) reads as a receipt, not a promotion
        + f'<p><a style="color:{_GOLD}" href="{escape(booking_url(lang), quote=True)}">{escape(t("Book a session"))}</a></p>'
        + session_html
        + _signature(lang)
        + paid
    )
    return t(BOOK_SUBJECT), _layout("", body, support=False, lang=lang)


def _unsub_footer(url: str, lang: str = "en", why: str = "You are receiving this because you shopped with us.") -> str:
    if not url:
        return ""
    return (
        f"{escape(tr(lang, why))} "
        f'<a style="color:{_GOLD}" href="{escape(url, quote=True)}">{escape(tr(lang, "Unsubscribe"))}</a>'
    )


def followup_email(name: str, item_titles: list[str] | None = None, unsubscribe_url: str = "", lang: str = "en") -> tuple[str, str]:
    """Sent about a week after a purchase. The copy is the same for every book."""
    t = partial(tr, lang)
    body = (
        _letter(
            t("Namaste, and welcome back."),
            t("By now, you've had a little time with your book. Some pages you probably read once and moved on.\n"
            "Others - I'd guess - you read twice, because something in them felt a little too accurate.\n"
            "That's not a coincidence. That's the numbers doing their work."),
            t("I'd love to hear what landed for you."),
            t("What did you learn about yourself that you didn't expect?\n"
            "What part of your Chronicle felt like it was written about you, specifically?\n"
            "Where did it challenge you - or confirm something you already knew deep down?"),
            t("Just hit reply and tell me. I read every single one myself, and your reflections often become the seed for the next "
            "chapter someone else needs."),
            t("Here's the thing about a book, though - it can only take you as far as the page.\n"
            "A personal reading takes you further. It maps your own 9-year cycles, the days that work for you and the ones that "
            "don't, so you're not just understanding your pattern - you're finally working with it instead of against it. "
            "That's the part a book alone can't give you."),
            t("If you've read this far and you're curious what that would look like for you, I'm not going anywhere. Reply to this "
            "email, message me on WhatsApp, or book a slot directly through the website - whichever feels easiest."))
        + _button(t("Book a session"), booking_url(lang))
        + _signature(lang)
    )
    return t("How has your Blueprint been speaking to you?"), _layout("", body, _unsub_footer(unsubscribe_url, lang), support=False, lang=lang)


def birthday_email(name: str, unsubscribe_url: str = "", lang: str = "en") -> tuple[str, str]:
    t = partial(tr, lang)
    first = first_name(name, lang)
    body = (
        _letter(
            t("🙏 Namaste {name},", name=first),
            t("Happy Birthday from all of us at My LifeChoices!"),
            t("Today isn't just another day on the calendar - it's the start of a brand new cycle around the sun for you. "
            "A fresh set of numbers, a fresh set of possibilities."),
            t("I'm Sharan Ji Baba, and on this day especially, I like to remind the NumberSaysSo family: your birthday is when your "
            "personal energy resets. It's the best time to pause, reflect, and ask - what do I want this year to carry?"),
            t("If you've ever been curious about what your numbers say about the year ahead - your 9-year cycles, what's opening up, "
            "what's winding down - this is the perfect moment for a personal reading."),
            t("Whenever you're ready, I'm just a message away 👇"))
        + _button(t("Book a personal reading"), booking_url(lang))
        + _letter(t("Wishing you a year of clarity, alignment, and high vibration ✨"))
        + f"<p>{escape(t('Keep shining,'))}<br><strong>Sharan Ji Baba</strong><br>" + _contact_lines(lang)
    )
    subject = t("🎂 Happy Birthday, {name} - Your New Year Around the Sun Begins", name=first)
    return subject, _layout("", body, _unsub_footer(unsubscribe_url, lang), support=False, lang=lang)


def newsletter_email(subject: str, body_html: str, unsubscribe_url: str) -> tuple[str, str]:
    """`body_html` is admin-authored trusted HTML (only admins can reach the send endpoint)."""
    footer = (
        f'You are receiving this because you have an account with us. '
        f'<a style="color:{_GOLD}" href="{escape(unsubscribe_url, quote=True)}">Unsubscribe</a>'
    )
    return subject, _layout(subject, body_html, footer)


# ---- retreat enquiries ------------------------------------------------------------------
# Wording rule: never state prices, dates, availability or policies here. Those come only from
# Sharan or the team in a personal reply.
ROOM_LABELS = {"twin": "Twin share", "private": "Private room", "unsure": "Not sure yet"}
LANGUAGE_NAMES = {"en": "English", "zh": "Chinese", "ja": "Japanese", "es": "Spanish"}  # for the team
SOURCE_LABELS = {"website": "Website form", "whatsapp": "WhatsApp", "email": "Email", "phone": "Phone",
                 "mira": "Mira (voice)", "make": "Make.com", "other": "Other"}


def _enquiry_rows(e: dict, lang: str = "en") -> str:
    rows = [
        ("Name", e.get("name")), ("Email", e.get("email")), ("Phone / WhatsApp", e.get("phone")),
        ("Country", e.get("country")), ("Preferred dates", e.get("preferred_dates")),
        ("Guests", str(e["guests"]) if e.get("guests") else ""), ("Room", tr(lang, ROOM_LABELS.get(e.get("room") or "", ""))),
        ("Message", e.get("message")),
    ]
    cells = "".join(
        f'<tr><td style="padding:4px 12px 4px 0;color:#8a87a6;vertical-align:top;white-space:nowrap">{escape(tr(lang, k))}: </td>'
        f'<td style="padding:4px 0">{escape(v).replace(chr(10), "<br>")}</td></tr>'
        for k, v in rows if v
    )
    return f'<table cellpadding="0" cellspacing="0" style="font-size:14px;margin:12px 0">{cells}</table>'


def retreat_ack_email(e: dict, lang: str = "en") -> tuple[str, str]:
    """Thank-you sent to the guest straight after a website enquiry."""
    t = partial(tr, lang)
    body = (
        _letter(
            t("Namaste {name},", name=first_name(e.get("name", ""), lang)),
            t("Thank you for your interest in the Reset Your Life retreat in Rishikesh. We have received your enquiry, "
            "and Sharan Babaji or a member of our team will reply to you personally."),
            t("Here is a copy of what you sent us:"))
        + _enquiry_rows(e, lang)
        + _letter(
            t("If you would like to add anything, simply reply to this email."),
            t("You are receiving this one email because you sent us an enquiry. "
            "We will only use your details to reply about the retreat, and to send you occasional news, as you asked."
            if e.get("marketing_consent") else
            "You are receiving this one email because you sent us an enquiry. "
            "We will only use your details to reply about the retreat."))
        + _signature(lang)
    )
    return t("We have received your retreat enquiry"), _layout("", body, support=False, lang=lang)


def retreat_notify_email(e: dict, admin_url: str) -> tuple[str, str]:
    """Tells the team about a new enquiry. Reply goes straight to the guest (reply_to)."""
    source = SOURCE_LABELS.get(e.get("source") or "", e.get("source") or "")
    language = LANGUAGE_NAMES[stored_lang(e)]
    news = "Yes" if e.get("marketing_consent") else "No"
    body = (
        f"<p>A new retreat enquiry has arrived ({escape(source)}).</p>"
        + _enquiry_rows(e)
        + f'<p style="font-size:13px;color:#8a87a6">Agreed to be contacted about this enquiry: Yes. Wants news emails: {news}. Website language: {language}.</p>'
        + "<p>Reply to this email to answer the guest directly, then mark it as Replied in the admin panel.</p>"
        + _button("Open Enquiries in the admin panel", admin_url)
    )
    return f"New retreat enquiry: {e.get('name', '')}", _layout("New retreat enquiry", body, support=False)


# -- Grekz Bots ------------------------------------------------------------------------------------
BOOK_NAMES = {
    1: "Idealistic Innovator", 2: "Pragmatic Negotiator", 3: "Realistic Taskmaster", 4: "Idealistic Strategist",
    5: "Pragmatic Architect", 6: "Realistic Protector", 7: "Idealistic Spiritualist", 8: "Pragmatic Commander", 9: "Realistic Creator",
}


def book_page_url(number: int, campaign: str = "grekz_book", lang: str = "en") -> str:
    return f"{site_url(lang)}/books/{number}?utm_source=email&utm_medium=email&utm_campaign={campaign}"


def reading_book_email(name: str, number: int, unsubscribe_url: str = "", lang: str = "en") -> tuple[str, str]:
    """Grekz Book: one email a few days after a free reading in the NumberSaySo app, about the reader's own book."""
    t = partial(tr, lang)
    title = t(BOOK_NAMES[number])
    body = (
        _letter(
            t("Namaste {name},", name=first_name(name, lang)),
            t("A few days ago you did a free NumberSaySo reading on my website. Your karmic number is **{number} - the {title}**.", number=number, title=title),
            t("The free reading gives you the outline. Your book fills it in, chapter by chapter, written for your number only."),
            t("If something in your reading felt true, this is the place to go deeper."))
        + _button(t("See Book {number} - {title}", number=number, title=title), book_page_url(number, lang=lang))
        + _letter(t("If you have a question about your reading, just reply to this email. I read every reply myself."))
        + _signature(lang)
    )
    footer = _unsub_footer(
        unsubscribe_url, lang, "You are receiving this because you did a free NumberSaySo reading on our website and asked us to stay in touch.")
    return t("Your number {number} - the {title}", number=number, title=title), _layout("", body, footer, support=False, lang=lang)


def trend(value: float, previous: float) -> str:
    """Week-on-week arrow for the Monday report, e.g. "▲ 25%", "▼ 10%", "= same" or "new"."""
    if value == previous:
        return "= same"
    if not previous:
        return "▲ new"
    pct = round((value - previous) / previous * 100)
    return f"{'▲' if value > previous else '▼'} {abs(pct)}%"


def _headline_row(label: str, value: str, arrow: str, note: str) -> str:
    colour = "#7fd6a4" if arrow.startswith("▲") else "#ff8a7a" if arrow.startswith("▼") else "#8a87a6"
    note_html = f'<br><span style="color:#8a87a6;font-size:12px">{escape(note)}</span>' if note else ""
    cell = "padding:10px 0;border-bottom:1px solid #23234d"
    return (f'<tr><td style="{cell}">{escape(label)}{note_html}</td>'
            f'<td style="{cell};text-align:right;color:{_GOLD};font-size:20px;font-weight:bold;white-space:nowrap">{escape(value)}</td>'
            f'<td style="{cell};text-align:right;color:{colour};font-size:13px;white-space:nowrap;padding-left:12px">{escape(arrow)}</td></tr>')


def weekly_report_email(week_label: str, headlines: list[tuple[str, str, str, str]], decisions: list[str], admin_url: str) -> tuple[str, str]:
    """Grekz Report: the Monday summary for the owners. `headlines` are (label, value, arrow, note); `decisions`
    are up to 3 yes/no questions. Everything is plain text and escaped here."""
    table = ('<table width="100%" cellpadding="0" cellspacing="0" style="font-size:14px">'
             + "".join(_headline_row(*h) for h in headlines) + "</table>")
    if decisions:
        items = "".join(f'<li style="margin:0 0 10px">{escape(d)}</li>' for d in decisions[:3])
        asks = (f'<p style="margin-top:22px"><strong style="color:{_GOLD}">Your decisions this week</strong></p>'
                f'<ol style="padding-left:20px;margin:0">{items}</ol>'
                + _letter("Answer in your Grekz chat with Claude, for example: 1 yes, 2 no. Nothing happens until you answer."))
    else:
        asks = _letter("No decisions needed this week.")
    body = _letter(f"Your online presence, {week_label}, compared with the week before.") + table + asks + _button("Open Insights", admin_url)
    return f"Grekz Report - {week_label}", _layout("Grekz Report", body, "Sent by Grekz Bots to the website owners only.", support=False)
