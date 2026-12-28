# My LifeChoices ecosystem map (the "terrain map")

One page that shows how the whole system fits together: front, back, up and over.
The same file lives in both repos (`Frontend/docs/ECOSYSTEM.md`, `Backend/docs/ECOSYSTEM.md`); change both together.
No passwords, keys or tokens ever go in this file. It names the *places* secrets live, never the secrets.

Last checked: 20 Dec 2026 (Encryption 1-9, Package A; stations, journeys and the Claude workspace added the same day).

## 1. The map

```mermaid
flowchart LR
  V[Visitor's browser] -->|HTTPS| FE[Website - React on Vercel<br/>my-lifechoices.com]
  FE -->|HTTPS + token| BE[Back office API - FastAPI on Render]
  BE --> DB[(Supabase<br/>Postgres + sign-in)]
  BE --> ST[(Supabase storage<br/>paid PDFs and ZIPs, private)]
  FE -->|checkout window| RZ[Razorpay]
  RZ -->|signed webhook| BE
  BE -->|email| RS[Resend - domain on Zoho]
  FE -->|admin picture upload, signed| CL[Cloudinary]
  FE --> GA[Google Analytics 4]
  FE --> EL[ElevenLabs widgets<br/>Mira, Baba Ji]
  WA[WhatsApp via Telnyx] -->|signed webhook, counts only| BE
  CR[Daily timer] -->|X-Jobs-Secret| BE
  BE -->|read only| GA
  BE -->|read only| EL
  AD[Admin - /secretadmin] -->|email code sign-in, X-Admin-Token| BE
  GH[GitHub - Frontend and Backend repos] -->|deploy on merge to main| FE
  GH -->|deploy on merge to main| BE
  subgraph UP[Up and over - Sharan's private Claude workspace]
    CP[Claude project Skills<br/>threads, memory, project files]
    TK[Scheduled tasks<br/>00:00 review, 00:20 pulse, Mon research]
    WP[Week Planner + Talk to GREKZ]
    GS[GREKZ Studio + studios<br/>drafts only]
  end
  CP -->|branch + PR, merge only after Sharan's yes| GH
  TK -->|reads titles| GH
  TK -->|writes the morning brief| WP
  GS -.->|drafts handed to Claude| CP
```

## 2. The stations (what each place does)

| Station | Where it lives | What it does | Who holds the keys |
|---|---|---|---|
| **Website (front)** | Vercel, built from the Frontend repo | Every public page, the shop, the free reading app, sign-in, the admin panel | Sharan's Vercel account |
| **Back office API (back)** | Render, built from the Backend repo | Logins, catalogue and prices, cart, checkout, download links, enquiries, leads, Insights, daily job | Sharan's Render account (secrets in its Environment screen) |
| **Database and logins** | Supabase | Customer accounts, orders, bookings, enquiries, leads, email log, gallery, newsletters. This **is** the CRM's memory | Sharan's Supabase account |
| **Paid book and course files** | Supabase private storage bucket | Masters of every PDF/ZIP. Never public; buyers get links that expire | Back office only |
| **Payments** | Razorpay | Takes the money. The server creates each order and checks the signature | Sharan's Razorpay account |
| **Email** | Resend, sending from the Zoho-managed domain | OTP codes, order and book emails, enquiry thank-yous, team notices, newsletters | Resend + Zoho accounts |
| **Pictures** | Cloudinary | Gallery and retreat photos uploaded from the admin panel; only the address is stored | Sharan's Cloudinary account |
| **Visitor numbers** | Google Analytics 4 | Visits and key events (add to cart, purchase, leads). Never names or emails | Sharan's Google account |
| **Mira** | ElevenLabs widget on `/retreats` | Voice and chat for retreat enquiries. Script, voice and allowed domains live in the ElevenLabs dashboard | Sharan's ElevenLabs account |
| **Baba Ji** | ElevenLabs widget in the free reading app | Talk with Baba Ji in Sharan's cloned voice | Same |
| **WhatsApp counts** | Telnyx (coexistence with the WhatsApp Business app) | Counts chats for Insights. Keeps no message text and no phone numbers | Sharan's Telnyx account |
| **Daily job** | cron-job.org calls `POST /jobs/daily` | Birthdays, 7-day follow-up, clean-up of unfinished sign-ups, resumes newsletters | cron-job.org account |
| **Domain** | Namecheap | `my-lifechoices.com` points at Vercel | Sharan's Namecheap account |
| **Code** | GitHub: `Sharanlifechoices/Frontend`, `Sharanlifechoices/Backend` | The source of truth for both sides. `main` = what is live | Sharan's GitHub account |

## 3. Journeys (how a visit travels through the stations)

Each journey passes through several stations. If one breaks, this tells you
which stations to look at.

**A. Someone buys a book or course**
Website shop → back office `/checkout` (works out the price itself, never trusts
the browser) → Razorpay window → `/checkout/verify` checks the signature →
order saved in Supabase → email with a 7-day download link (Resend) → the buyer
also sees a 24-hour link on the website and in "My purchases".

**B. Someone books a session**
Website session card → pick a date and a Singapore-time slot (`/availability`)
→ same payment road as A → booking saved → shows in admin **Bookings**.

**C. Retreat enquiry**
`/retreats#enquire` form → `POST /retreat-enquiries` → saved → thank-you email to
the guest and a notice to the team → admin **Retreat enquiries** tab (status,
notes). WhatsApp, phone and email enquiries can be logged there by hand.

**D. Contact Us, WizTec and free reading leads**
The green WhatsApp button, the WizTec page and the free reading app each save the
person (only with their consent tick) via `POST /contact-leads`, then open
WhatsApp → admin **Contact Us leads** tab and the Insights counts.

**E. Sign-up and sign-in**
Sign-up form → 6-digit code by email → verified → signed in. The guest cart
merges into the account cart. Passwords follow the same rules on both sides.

**F. The admin panel (the CRM)**
`/secretadmin` → website email + password → 6-digit code by email → admin token
for the session. The back office checks the person's role (owner or admin) on
every single call.

**G. Insights (the dashboard inside the CRM)**
Admin **Insights** tab → `GET /admin/insights` → totals from Supabase plus GA4
visitors, Mira conversations and WhatsApp counts, and a **Health** line for
each feed.

**H. Lead sources**
The first visit's campaign tags (utm), referring site and landing page are kept
in the visitor's browser for 90 days and sent with sign-up, enquiry, Contact Us
and checkout. Nothing personal is in it. Insights groups them by campaign.

**I. Languages**
English is the source. `/zh`, `/ja` and `/es` are the same site with a
dictionary; anything not yet translated shows in English. The free reading app
has its own translated copies made by `tools/build_numbersayso.py`.

## 4. Junctions (where things cross) and who guards them

Each junction has a check in code and a guard from the Kavach team 1-9 (the security team beside SOF 1-9).

| # | Junction | What crosses | Check in code | Guard |
|---|---|---|---|---|
| 1 | Visitor -> website | pages, the app bundle (public by design) | HTTPS; Vercel security headers + HSTS in `vercel.json` (PR 61) | 1 Surya, key keeper |
| 2 | Website -> API | sign-in, cart, orders, forms | short-lived access token in memory, refresh token, CORS allowlist, rate limits, security headers | 2 Chandra, home guard |
| 3 | Admin -> API | CRM, users, bookings, uploads | password + emailed 6-digit code, owner/admin roles checked on every call, lockout; password reset and delete are owner-only | 3 Guru, CRM gatekeeper |
| 4 | Bots -> website | scraping of pages and book text | robots rules and bot blocking (PR 59, waiting); free reading chapters currently public in full (Sharan's choice) | 4 Rahu, scraper hunter |
| 5 | API -> email | receipts, codes, book mail, newsletters | Resend; every email logged in `email_log`; unsubscribe tokens | 5 Budh, message sealer |
| 6 | Payments | money and orders | server sets the price, Razorpay signature checked, webhook signed, one idempotent routine | 6 Shukra, treasure keeper |
| 7 | Secrets | API keys, database keys | only in Render / Vercel environment settings and Google Password Manager; GitHub secret scanning + push protection on | 7 Ketu, secret keeper |
| 8 | Database and files | customer records, paid PDFs | Row Level Security on every table; paid files private, buyers get signed links that expire | 8 Shani, backup builder |
| 9 | Alarms | errors, odd sign-ins | request log with `request_id`, Insights health line, admin lockout | 9 Mangal, alarm |

## 5. Bypasses (planned fallbacks, so one failure does not stop a sale)

- **Payment verify can't be reached** -> the Razorpay webhook finishes the order on the server; the buyer sees "payment received, finishing your order".
- **Signed picture upload not set up yet** -> admin uploads fall back to the old unsigned Cloudinary preset. Remove the fallback once `CLOUDINARY_API_KEY` / `CLOUDINARY_API_SECRET` are on Render and the preset is set to Signed.
- **Email not configured** -> `EMAIL_MODE=mock` writes emails to the log instead of sending.
- **GA4, ElevenLabs or Telnyx keys missing** -> the Insights cards say "not connected yet"; nothing else breaks.
- **Guest cart** -> kept in the browser until it is paid for, or until sign-in, then merged on the server.
- **Guest checkout** -> a buyer without an account pays with just an email (`/checkout/guest`). The order waits without an owner and joins their account when they sign up or sign in with that email.
- **The short-lived login token runs out** -> one silent refresh and a retry, then sign in again.
- **A visitor says "No thanks" to cookies, or GA4 has no ID** -> nothing loads, nothing is tracked, the site works the same.
- **Mira's widget cannot open** -> "Ask Mira" scrolls to the enquiry form.
- **A sentence has no translation yet** -> it shows in English.
- **A book video id is empty** -> Baba's own day video plays instead.
- **A personal admin cannot sign in** -> the old shared admin secret is offered only while the back office says it is still active.

## 6. Up and over: the private Claude workspace

This layer plans, writes, checks and reports. It never changes the live website
by itself: everything it builds comes down the build road in section 7.

- **The Claude project "Skills"**: Sharan talks to the coordinator in the project
  chat; each piece of work gets its own thread. **Project memory** keeps the
  lasting facts and decisions; **project files** hold drafts, previews and
  build scripts.
- **Skill "my-lifechoices-operations"**: how Sharan works, the systems and the
  approval rules. Updated when a piece of work changes how things run.
- **Scheduled tasks** (Singapore time, read-only except the planner):
  - **GREKZ midnight review**, daily 00:00: reads the planner, GitHub, the
    project threads and the calendar; writes the morning brief and one 08:30
    calendar reminder.
  - **GREKZ pulse reader**, daily 00:20: adds the "daily pulse" totals email to
    the brief. The pulse email itself waits on Backend PR #13 (off by default),
    so until that is merged this task finds nothing.
  - **GREKZ weekly research desk**, Mondays 05:17: finds new avenues by number
    character and writes them to the planner.
- **Week Planner + Talk to GREKZ (the Eye)**: Sharan's private dashboard: week
  grid, journal, sales close, daily notes, the morning brief, security checks
  and the organisation map. Private artifacts keep their own data; they cannot
  read the live website directly, so any live numbers arrive through a scheduled
  task.
- **GREKZ Studio** and the project studios (Tarot, Soulmate Sketch, Encryption
  1-9, Package A): bots 1-9 prepare drafts only. Nothing they make is posted,
  sent or published without Sharan's yes.

## 7. How a change travels (the workflow manual)

1. Work happens on a branch, never straight on `main`.
2. A pull request (PR) is opened. Vercel builds a **preview** of the website for every frontend PR. Backend tests: `pytest -q`.
3. Security checks on every PR: GitHub secret scanning; `npm audit --omit=dev` and `pip-audit` before merging.
4. **Sharan says yes** -> the PR is merged into `main`. Vercel (website) and Render (API) deploy `main` automatically.
5. Database changes are SQL files in `Backend/supabase/migrations/`, run by Sharan in the Supabase SQL editor, **backend first, then frontend**.
6. Every finished piece is logged on the Grekz Bots page ("What changed") and in GREKZ Studio.

Never in the frontend: book or course file addresses, admin secrets, or any key that is not public by design.
7. Also needs Sharan's yes, whatever the PR: spending, payment settings, deletions, public posts and bulk messages.
8. After a merge: project memory, this map (if a station, journey or junction changed), the `my-lifechoices-operations` skill and GREKZ Studio are updated, so the whole team stays in step.
9. Undo: any merge can be reversed with a new PR; Vercel and Render can also roll back to the previous deploy from their dashboards.

## 8. Open items (20 Dec 2026)

Merged on 20 Dec: Backend #10 (book email + Monday report, off until its Render settings are on) and security stage 1 (Backend #15, Frontend #61).

- Signed picture uploads: put `CLOUDINARY_API_KEY` / `CLOUDINARY_API_SECRET` on Render, then set the Cloudinary preset to Signed.
- Make both repos private; turn on Dependabot alerts and security updates.
- Change reused/weak passwords on the 8 key accounts and add authenticator sign-in.
- Decide: free reading app chapters in full or previews; merge PR 59 (bot blocking), now that PR 61 is in.
- Check the Supabase plan's backups, or keep a weekly export.

### Pull requests waiting (none of these is live until merged)

| Repo | PR | What it does |
|---|---|---|
| Frontend | #59 | Keep AI robots out and mark the site as ours |
| Frontend | #60 + Backend #14 | Soulmate Sketch page and its leads |
| Frontend | #26 | Numerology: spinning flat earth with the 9 planets and zodiac |
| Frontend | #34 + Backend #12 | Mira on WhatsApp |
| Backend | #13 | GREKZ daily pulse email (feeds the pulse reader) |
| Backend | #9 | Email the team when someone uses Contact Us |

## 9. When something looks wrong

1. **Admin → Insights → Health**: each feed (daily job, email, GA4, Mira,
   WhatsApp) says when it last worked.
2. **Error message on the website**: it carries a request number. The same
   number is the `request_id` in the Render logs, which shows exactly what
   happened (secrets are blanked out).
3. **Payments**: Razorpay dashboard → payment → its webhook delivery.
4. **Emails**: Resend dashboard, and the email log behind Insights.
5. **Website did not change after a merge**: Vercel → Deployments.
   **Back office did not change**: Render → Events.

## 10. Keeping this map true

- Add a new station, journey, junction or bypass here in the **same PR** that creates it.
- Refresh section 7 when PRs are merged or closed.
- Developer detail lives in `CLAUDE.md` (Frontend) and `README.md` (Backend);
  this file stays plain and short.
- Both repositories are public today: no keys, passwords, personal details, customer data or private links here.
