# My LifeChoices ecosystem map (the "terrain map")

One page that shows how the whole system fits together: front, back, up and over.
The same file lives in both repos (`Frontend/docs/ECOSYSTEM.md`, `Backend/docs/ECOSYSTEM.md`); change both together.
No passwords, keys or tokens ever go in this file. It names the *places* secrets live, never the secrets.

Last checked: 20 Dec 2026 (Encryption 1-9, Package A).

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
```

## 2. Junctions (where things cross) and who guards them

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

## 3. Bypasses (planned fallbacks, so one failure does not stop a sale)

- **Payment verify can't be reached** -> the Razorpay webhook finishes the order on the server; the buyer sees "payment received, finishing your order".
- **Signed picture upload not set up yet** -> admin uploads fall back to the old unsigned Cloudinary preset. Remove the fallback once `CLOUDINARY_API_KEY` / `CLOUDINARY_API_SECRET` are on Render and the preset is set to Signed.
- **Email not configured** -> `EMAIL_MODE=mock` writes emails to the log instead of sending.
- **Mira on WhatsApp switched off** (`MIRA_WHATSAPP`, the normal state until Sharan says otherwise) -> no "Ask Mira" link shows and she answers nobody. When on, she answers only people booking a personal session; everyone else on Sharan's number gets silence.
- **GA4, ElevenLabs or Telnyx keys missing** -> the Insights cards say "not connected yet"; nothing else breaks.
- **Guest cart** -> kept in the browser until it is paid for, or until sign-in, then merged on the server.
- **Guest checkout** -> a buyer without an account pays with just an email (`/checkout/guest`). The order waits without an owner and joins their account when they sign up or sign in with that email.

## 4. How a change travels (the workflow manual)

1. Work happens on a branch, never straight on `main`.
2. A pull request (PR) is opened. Vercel builds a **preview** of the website for every frontend PR. Backend tests: `pytest -q`.
3. Security checks on every PR: GitHub secret scanning; `npm audit --omit=dev` and `pip-audit` before merging.
4. **Sharan says yes** -> the PR is merged into `main`. Vercel (website) and Render (API) deploy `main` automatically.
5. Database changes are SQL files in `Backend/supabase/migrations/`, run by Sharan in the Supabase SQL editor, **backend first, then frontend**.
6. Every finished piece is logged on the Grekz Bots page ("What changed") and in GREKZ Studio.

Never in the frontend: book or course file addresses, admin secrets, or any key that is not public by design.

## 5. Open items (20 Dec 2026)

- Backend PR 15 and Frontend PR 61 (security headers, hidden API map, owner-only actions, signed uploads, React Router update): ready, waiting for Sharan's yes.
- Make both repos private; turn on Dependabot alerts and security updates.
- Change reused/weak passwords on the 8 key accounts and add authenticator sign-in.
- Decide: free reading app chapters in full or previews; merge PR 59 (bot blocking) after PR 61.
- Check the Supabase plan's backups, or keep a weekly export.
