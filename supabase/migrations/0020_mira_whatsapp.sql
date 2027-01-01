-- 0020: Mira on WhatsApp. Her chat memory, sessions booked on WhatsApp, and payment-link orders.
-- Run once in the Supabase SQL editor before setting MIRA_WHATSAPP=on.

-- Orders made by Mira on WhatsApp are paid through a Razorpay payment link (no website checkout).
alter table public.orders drop constraint if exists orders_source_check;
alter table public.orders add constraint orders_source_check check (source in ('cart', 'direct', 'legacy', 'whatsapp'));
alter table public.orders add column if not exists razorpay_payment_link_id text;

-- What Mira and the customer said, so she remembers the chat. Keyed by the same hashed contact as
-- whatsapp_events (never the phone number). Rows older than 30 days are removed by the daily job.
create table if not exists public.mira_messages (
  id bigint generated always as identity primary key,
  contact text not null,
  role text not null check (role in ('user', 'assistant')),
  content jsonb not null,
  created_at timestamptz not null default now()
);
create index if not exists mira_messages_contact_idx on public.mira_messages (contact, created_at desc);
alter table public.mira_messages enable row level security;  -- service role only

-- Who a session is for and their birth details, collected by Mira for the reading:
-- {"name", "birth_date" (YYYY-MM-DD), "birth_time", "birth_place"}. Shown on the admin Bookings card.
alter table public.bookings add column if not exists reading_details jsonb not null default '{}'::jsonb;

-- The WhatsApp reminder an hour before a session.
alter table public.bookings add column if not exists whatsapp_ok boolean;                      -- their answer to Mira; null = see the order
alter table public.bookings add column if not exists reminded_for text not null default '';    -- "<date> <slot>" already reminded, so a moved session is reminded again
alter table public.bookings add column if not exists coming_for text not null default '';      -- "<date> <slot>" they said yes to
