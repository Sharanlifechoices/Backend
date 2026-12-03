-- WhatsApp activity for the Insights tab (Telnyx, WhatsApp Business app coexistence).
-- Privacy: NO message text and NO phone numbers are stored. Each chat partner is a keyed hash, so the
-- dashboard can count chats, new contacts and reply times without knowing who anyone is.
create table if not exists public.whatsapp_events (
  event_id text primary key,                     -- Telnyx event id (retries are ignored)
  occurred_at timestamptz not null,
  direction text not null check (direction in ('in', 'out')),
  origin text not null default '' check (origin in ('customer', 'phone_app', 'api', '')),
  contact text not null,                         -- keyed hash of the other person's number
  created_at timestamptz not null default now()
);
create index if not exists whatsapp_events_time_idx on public.whatsapp_events (occurred_at desc);
alter table public.whatsapp_events enable row level security;  -- no policies: only the back office reads it

-- First time each (hashed) contact wrote to us, for "new WhatsApp contacts".
create table if not exists public.whatsapp_contacts (
  contact text primary key,
  first_seen timestamptz not null
);
create index if not exists whatsapp_contacts_first_idx on public.whatsapp_contacts (first_seen desc);
alter table public.whatsapp_contacts enable row level security;
