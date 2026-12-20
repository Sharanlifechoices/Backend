# My LifeChoices ecosystem: the terrain map

This is the plain-language manual for how the whole My LifeChoices system fits
together: the front (the website people see), the back (the office behind it),
the "up and over" (Sharan's private Claude workspace that plans and watches),
the junctions where they meet, the bypasses that keep things working when one
road is closed, and the road every new build travels.

The same file lives in both repositories:
`Sharanlifechoices/Frontend` → `docs/ECOSYSTEM.md` and
`Sharanlifechoices/Backend` → `docs/ECOSYSTEM.md`. Change them together.

> Both repositories are public today. This file holds **no** keys, passwords,
> personal details, customer data or private links, and must never hold any.
> Secrets live only in the Render and Vercel settings screens and in Sharan's
> password manager.

Last checked: 20 December 2026.

---

## 1. The map at a glance

```
                         UP AND OVER  (Sharan's private Claude workspace)
   ┌────────────────────────────────────────────────────────────────────────┐
   │  Claude project "Skills"  ──  threads, project memory, project files   │
   │  Scheduled tasks: midnight review 00:00 · pulse reader 00:20 ·         │
   │                   research desk Mon 05:17 (Singapore time)             │
   │  Week Planner + Talk to GREKZ (the Eye) · GREKZ Studio · studios       │
   └───────────────┬───────────────────────────────────────┬────────────────┘
                   │ reads GitHub, writes the planner       │ opens PRs
                   ▼                                        ▼
   VISITOR ──► FRONT: www.my-lifechoices.com  ◄── GitHub: Frontend repo
               (React site on Vercel)                 (merge to main = live)
               /, /retreats, /numerology, /shop,
               /free-reading, /wiztec, /zh /ja /es,
               /secretadmin (the CRM)
                   │  every call goes through one door: src/lib/api.js
                   ▼
               BACK: the back office API  ◄────────── GitHub: Backend repo
               (FastAPI on Render)                     (merge to main = live)
        ┌──────────┼───────────┬────────────┬────────────┬────────────┐
        ▼          ▼           ▼            ▼            ▼            ▼
    Supabase    Razorpay     Resend      Supabase      GA4 /       Telnyx
    database    payments     email       private      ElevenLabs   WhatsApp
    + logins    (webhook     (domain     file         (read-only   (counts
    (the CRM    back in)     on Zoho)    bucket       numbers for  only)
    records)                             (PDF/ZIP)    Insights)

   Side roads:  Cloudinary (pictures, uploaded from the admin panel)
                ElevenLabs widgets (Mira on /retreats, Baba Ji in the free reading)
                cron-job.org (wakes the daily job)  ·  Namecheap (the domain)
```

---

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

---

## 3. The junctions (how the roads meet)

Each junction is a journey through the stations. If one breaks, this tells you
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

---

## 4. The bypasses (safety nets when a road is closed)

| If this road is closed... | ...the bypass |
|---|---|
| The buyer's browser closes before `/checkout/verify` | Razorpay's webhook settles the order on the server. Both roads use one routine, so nobody is charged or emailed twice |
| The short-lived login token runs out | One silent refresh and a retry, then sign-in again |
| Email is not set up (local testing) | `EMAIL_MODE=mock` writes emails and codes to the log instead of sending |
| GA4 has no ID, or a visitor says "No thanks" | Nothing loads, nothing is tracked, the site works the same |
| Mira's widget cannot open | "Ask Mira" scrolls to the enquiry form instead |
| A sentence has no translation yet | It shows in English |
| A book video id is empty | Baba's own day video plays instead |
| GA4, ElevenLabs or Telnyx keys are missing | Insights says "not connected yet" for that card only |
| A paid file must stay private | Links are signed and expire; the bucket address never reaches a browser |
| A personal admin cannot sign in | The old shared admin secret is offered only while the back office says it is still active |

---

## 5. Up and over: the private Claude workspace

This layer plans, writes, checks and reports. It never changes the live website
by itself: everything it builds comes down the build road in section 6.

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

---

## 6. The build road (how a change reaches the live site)

```
 idea ─► thread ─► branch ─► pull request ─► preview ─► Sharan's YES ─► merge ─► live
  (Sharan)  (Claude)  claude/...   (GitHub)    (Vercel)    (card or chat)  (main)   (auto)
```

1. **Idea**: Sharan asks in the project chat or a thread.
2. **Branch**: Claude works on a `claude/...` branch, never on `main`.
3. **Pull request**: one PR per repo that changes; a change to what the back
   office sends or receives is made in **both** repos together.
4. **Checks**: backend tests (`pytest`), frontend build and lint, and a Vercel
   **preview** link (opens in Sharan's own signed-in browser).
5. **Sharan's yes**: needed before any merge. Also needed before anything that
   cannot be undone: spending, payments, deletions, public posts, bulk messages.
6. **Database changes** (`supabase/migrations/00NN_*.sql`): Sharan runs them in
   the Supabase SQL editor, in number order, **before** the code that needs them
   goes live. Claude gives the exact file and checks the result.
7. **Merge to `main`**: Vercel rebuilds the website and Render rebuilds the back
   office from `main` (check each dashboard's deploy list if unsure).
8. **After**: project memory, this map (if a station or junction changed), the
   operations skill and GREKZ Studio are updated, so the whole team stays in step.

Undo: every merge can be reverted with a new PR; Vercel and Render can also roll
back to the previous deploy from their dashboards.

---

## 7. Waiting on the road (open pull requests, 20 Dec 2026)

| Repo | PR | What it does |
|---|---|---|
| Frontend | #61 + Backend #15 | Security stage 1: safety headers, hidden API map, owner-only user changes, signed picture uploads |
| Frontend | #59 | Keep AI robots out and mark the site as ours |
| Frontend | #60 + Backend #14 | Soulmate Sketch page and its leads |
| Frontend | #26 | Numerology: spinning flat earth with the 9 planets and zodiac |
| Frontend | #34 + Backend #12 | Mira on WhatsApp |
| Backend | #13 | GREKZ daily pulse email (feeds the pulse reader) |
| Backend | #10 | Book email after a free reading, and the Monday report |
| Backend | #9 | Email the team when someone uses Contact Us |

Nothing in this list is live until it is merged.

---

## 8. When something looks wrong

1. **Admin → Insights → Health**: each feed (daily job, email, GA4, Mira,
   WhatsApp) says when it last worked.
2. **Error message on the website**: it carries a request number. The same
   number is the `request_id` in the Render logs, which shows exactly what
   happened (secrets are blanked out).
3. **Payments**: Razorpay dashboard → payment → its webhook delivery.
4. **Emails**: Resend dashboard, and the email log behind Insights.
5. **Website did not change after a merge**: Vercel → Deployments.
   **Back office did not change**: Render → Events.

---

## 9. Keeping this map true

- Add a new station, junction or bypass here in the **same PR** that creates it.
- Refresh section 7 when PRs are merged or closed.
- Developer detail lives in `CLAUDE.md` (Frontend) and `README.md` (Backend);
  this file stays plain and short.
