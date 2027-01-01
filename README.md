# My LifeChoices API

FastAPI backend for the My LifeChoices store (frontend repo: `Sharanlifechoices/Frontend`).
Supabase (Postgres + auth), Resend for email, Razorpay for payments. Deployed on Render.
Whole-system map (junctions, guards, fallbacks, how a change goes live): [docs/ECOSYSTEM.md](docs/ECOSYSTEM.md).

## Run locally

```
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
copy .env.example .env          # then fill it in (see below)
.venv\Scripts\python -m uvicorn app.main:app --port 8000
.venv\Scripts\python -m pytest -q          # needs SUPABASE_URL=https://x.supabase.co SUPABASE_ANON_KEY=a.b.c in the environment
```

Logs: JSON lines on stdout and `logs/api.log`. Every request, response and outgoing call (Supabase, Resend, Razorpay)
is logged with a `request_id` (also returned as `X-Request-ID`). Passwords, tokens, signatures, OTP codes and secrets are
redacted. In production (`ENV=production`) customers' details stay out of the logs: request, response and outgoing bodies and
query values are not logged, and email addresses are masked (`ab***@example.com`). Crash logs keep where an error happened and its type and code, not its message. With `EMAIL_MODE=mock` emails (including OTP codes) are logged instead of sent.

## Supabase setup
Run `supabase/migrations/0001` … `0007` in the SQL editor, in order. In Authentication → Providers → Email, switch
"Confirm email" **off** (the API sends its own OTP and confirms users itself).

## Environment
See `.env.example`. Required: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` (server only),
`OTP_SECRET`, `ADMIN_SECRET`, `JOBS_SECRET` (generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`).
Payments: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`. Email: `EMAIL_MODE=resend`, `RESEND_API_KEY`,
`RESEND_FROM_EMAIL`. `FRONTEND_URL` / `EXTRA_CORS_ORIGIN` control CORS; `PUBLIC_API_URL` is used in email links.
GREKZ daily pulse (optional, owner only): `GREKZ_PULSE_EMAILS` (comma-separated; empty = the owner(s) in the admin team, `off` = nobody). The daily job then emails
a totals-only summary (subject "GREKZ daily pulse - <date>": last 24 hours and 7 days of contacts, leads, paid orders and
sales, visitors, WhatsApp counts, what is waiting) once per Singapore day; the owner's private GREKZ Eye reads it from Gmail.

Insights tab (optional): `GA4_PROPERTY_ID` + `GA4_SERVICE_ACCOUNT_JSON` (a Viewer service account on the GA4 property,
Analytics Data API enabled) for visitor numbers; `ELEVENLABS_API_KEY` (read-only) for Mira's conversations
(`ELEVENLABS_AGENT_ID` defaults to Mira's public agent id); `TELNYX_PUBLIC_KEY` for WhatsApp chats (Telnyx
coexistence with the WhatsApp Business app; webhook `POST /webhooks/telnyx`, migration 0019). WhatsApp keeps no
message text and no phone numbers: each contact is a keyed hash (`WHATSAPP_HASH_KEY`, else `OTP_SECRET`; changing
it restarts the "new contacts" count), and that webhook's bodies are never logged. Without these keys the tab says
"not connected yet".
Mira on WhatsApp (optional, `app/modules/mira`, migration 0020; personal session bookings only, Sharan 2026-12-30):
`MIRA_WHATSAPP=on`, `TELNYX_API_KEY` (sends her replies from `WHATSAPP_BUSINESS_NUMBER`, default +6589220656),
`ANTHROPIC_API_KEY` (`MIRA_MODEL`, default claude-haiku-5-5), `MIRA_NOTIFY_EMAILS` (chats she passes on). The number is
Sharan's own, so she answers only people who start from an "Ask Mira" link (`GET /mira/whatsapp`, message ending in
`#reading`), are in a chat with her from the last 3 days, or have a coming session booked with that same phone number
(`access.same_person`: country code must agree). Nobody else's text is stored or sent to Claude. She offers open Tuesday and
Thursday times on both clocks, books with a 30-minute Razorpay payment link (orders `source=whatsapp`; enable the
`payment_link.paid` event on the Razorpay webhook), confirms and shows a person their own booking,
moves it to another open time herself (the team gets an email), and collects name and birth date, time and place into
`bookings.reading_details`. No refunds (Sharan, 2026-12-30); disputes, cancellations and "I want SharanJi" are passed to the team.
She stays quiet for `MIRA_QUIET_HOURS` (12) after Sharan writes to that person from the phone app or after she passes a chat
on. Chat memory (`mira_messages`) is keyed by the hashed contact and deleted after 30 days; chat text is never logged.
`TELNYX_MESSAGING_PROFILE_ID` is needed too: Telnyx does not look the profile up for a number that is not its own.
Reminder an hour before a session (`mira/reminders.py`): on once `MIRA_REMINDER_TEMPLATE` names a template Meta has approved
(category UTILITY, language `en`, text = `TEMPLATE_BODY`) and cron-job.org calls `POST /jobs/reminders` every 5 minutes with
`X-Jobs-Secret`. Only people who agreed get it (tick box at checkout, or their yes to Mira). It follows a moved session,
skips a cancelled one, and "yes" is noted in `bookings.coming_for`. Every template is charged, also inside the 24-hour window.
An unpaid link does not hold its time: if two people pay for the same one, the first is confirmed and Mira moves the second.

## API overview
| Area | Endpoints |
|---|---|
| Auth | `POST /auth/signup, /resend-otp, /verify-otp, /login, /refresh, /logout, /forgot-password, /reset-password`, `GET/PATCH /me` |
| Catalog and cart | `GET /catalog`, `POST /cart/recommendations`, `GET/POST/PATCH/DELETE /cart…`, `POST /cart/merge` |
| Orders | `POST /checkout`, `/checkout/session`, `/checkout/verify`, `/checkout/guest`, `/checkout/guest/verify`, `/webhooks/razorpay`, `GET /orders`, `GET /availability?date=` |
| Downloads | `GET /downloads/{order_item_id}?exp=&sig=` (signed, expiring; redirects a paid buyer to a 5-minute storage link; with translations it first shows a page with the buyer's own language as the main button and the others below, `&lang=en\|zh\|ja\|es`) |
| Book languages | admin `GET /admin/translations`, `POST /admin/translations/upload-url`, `DELETE /admin/translations/{item_id}/{lang}`; `GET /catalog` lists `languages` per book and course |
| Retreat enquiries | `POST /retreat-enquiries` (website form: saves, thanks the guest, emails `RETREAT_NOTIFY_EMAILS`); admin `GET/POST /admin/retreat-enquiries`, `GET/PATCH /admin/retreat-enquiries/{id}` (status new/replied/booked/closed, notes; POST logs WhatsApp/email/phone enquiries, later Mira/Make) |
| Contact Us leads | `POST /contact-leads` (floating Contact Us form, the free reading app `numbersayso_app` and the WizTec page `wiztec`: saves the person with consent, then the site opens WhatsApp); admin `GET /admin/contact-leads`, `PATCH /admin/contact-leads/{id}` |
| People | admin `GET /admin/people?status=&number=&q=` (one card per person: accounts, leads, enquiries and orders joined by email, with their number 1-9, status and a flag when they have waited more than 24 hours) and `GET /admin/people/card?key=` (that person's timeline). Read-only, nothing is copied: status and notes are changed on the lead or enquiry itself. The four steps are the same everywhere (new, replied, customer, closed; retreat enquiries store customer as `booked`) |
| Insights | admin `GET /admin/insights?days=7\|30\|90\|365`: totals only (contacts, sources, funnel, completeness, sales, birthdays, karmic numbers, leads and buyers by number 1-9, emails, follow-ups (with who has waited over 24 hours), WizTec, campaigns by utm_campaign, website languages (visitors and readings by page address, contacts and orders by first page), a health line per data feed, plus GA4, Mira and WhatsApp when connected). Each `/jobs/daily` run leaves one `email_log` row of kind `job-daily` (not an email) for the health line |
| Grekz Bots | Inside the daily job: **Grekz Book** emails a free-reading-app lead (consent ticked, has a date of birth) about the book for their own karmic number 3 days after the reading, once per person and number, skipping owners of that book and unsubscribed people (`GREKZ_BOOK_EMAILS=true` to switch on). **Grekz Report** emails `GREKZ_REPORT_EMAILS` on Mondays (Singapore): five headline numbers with week-on-week arrows and up to three yes/no decisions, totals only |
| Public | `GET /gallery`, `GET/POST /unsubscribe?token=`, `PUT /me/subscription` |
| Admin sign-in | `GET /admin-login/status`, `POST /admin-login/start` (email + password, emails a code), `POST /admin-login/verify` (code -> admin token) |
| Admin (`X-Admin-Token`) | `/admin/me`, `/admin/retreat-enquiries`, `/admin/team` (owners add/remove admins),  `/admin/orders`, `/users` (+ password, delete), `/bookings`, `/availability`, `/gallery`, `/newsletters`, `/newsletter/audience` |
| Jobs (`X-Jobs-Secret`) | `POST /jobs/daily` (birthdays, 7-day follow-up, stale-signup cleanup, resumes interrupted newsletters) |

Lead sources: sign-up, retreat enquiry, Contact Us and checkout accept an optional `attribution` object (first visit's
utm tags, referrer host, landing path; nothing personal). It is stored as `channel` + `attribution` (migration 0018);
before that migration runs the rows are saved without it. Every email the site sends is written to `email_log`
(the daily jobs and newsletters keep their own rows). The order email ends with a receipt (number `ML-xxxxxxxx`,
date, Razorpay payment reference, each item, total).

Guest checkout: `/checkout/guest` takes an email, an optional name and phone, and the item ids (a name is required for a
session). The order has no `user_id` until the buyer proves the email is theirs (sign-up code or sign-in); then
`link_guest_orders` moves it, and its bookings, to the account.

Payments: the server computes the price and creates the Razorpay order; `/checkout/verify` checks the signature and the
webhook is a safety net. Both go through one idempotent routine, so replays never double-book or double-email.

## Deploying (Render)
`render.yaml` defines a Docker web service. Set the secrets in the Render dashboard. Then:
1. Razorpay dashboard → webhook for `payment.captured` → `https://<render-url>/webhooks/razorpay` (secret → `RAZORPAY_WEBHOOK_SECRET`).
2. cron-job.org → daily `POST https://<render-url>/jobs/daily` with header `X-Jobs-Secret: <JOBS_SECRET>`.
3. Resend: verify the sending domain (DNS records at the Zoho-managed domain), then set `EMAIL_MODE=resend`.
4. Vercel: `VITE_API_URL=https://<render-url>`.

## Paid downloads
Book and course files live in the `products` Supabase bucket, which should be **private**. `catalog_items.pdf_url` holds
`storage://products/<path>` and is never sent to a browser: emails get a 7-day `/downloads/...` link, the website
(checkout success, profile) a 24-hour one, both minted for that buyer's order line. Moving files there and switching
the bucket to private is `python -m app.tools.secure_downloads` (`--dry-run`, `--apply`, `--make-bucket-private`).
`PUBLIC_API_URL` must be the live API address, since download links point at it.

### Translations
A translated copy is a file `translations/<item_id>.<zh|ja|es>.<time>-<random>.<pdf|zip>` in the same private bucket: no
table and no migration. The newest file per item and language is the one delivered, to past buyers too. Files go in
through the admin tab "Book languages", which refuses to work while the bucket is public; "Stop offering" moves them to
`translations-withdrawn/`. One purchase covers every language; the buyer's own (the one they shopped in) is offered first, English when theirs
does not exist yet. The list is cached for 5 minutes; if storage does not
answer, the shop carries on in English (`app/modules/downloads/translations.py`).

### Email languages
Customer emails (codes, receipts, book mails, reminders, birthday, follow-ups, enquiry thank-you) go out in the language
of the page the person was on: the website sends `lang` (`zh`, `ja`, `es`; nothing stored means English), kept as
`attribution.lang` on the profile, order, enquiry or lead (`app/core/languages.py`). Wording is in
`app/core/translations.py`, keyed by the English sentence; anything missing goes out in English. Team emails, admin codes
and the newsletter stay as written. Error messages stay English in the API; the website translates them.

## Admin access
Admins are ordinary website accounts with a role (`owner` or `admin`) kept in the account's Supabase `app_metadata`
(server-writable only; no table needed). Signing in at `/secretadmin` takes the website password plus a 6-digit code
emailed to the account, and gives a signed token for `ADMIN_SESSION_HOURS`. Every call re-checks the role, so removing
someone in the Team tab locks them out within 30 seconds. Owners manage the team; admins cannot change an owner's account.

Switch-over: the old shared `ADMIN_SECRET` keeps working until an owner has signed in personally once. With it you can
add the first owner (Team tab). After that it is refused. **Lost access?** Set `ADMIN_SHARED_SECRET_FALLBACK=true` on Render,
sign in with `ADMIN_SECRET`, fix the team, then set it back to `false`.

## Importing the old Firestore data (one-off)
`python -m app.tools.firestore_migration` is a dry run (read-only on Firestore, saves a JSON backup under `backups/`);
add `--apply` to write to Supabase. Safe to re-run. See the module docstring.

## Known limits
- Rate limiting is in memory (single instance).
- Changing a user's password does not end their existing sessions (they expire within about an hour).
