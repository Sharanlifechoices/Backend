-- 0018: lead sources, Contact Us leads and an index for the email log (the Insights tab).
-- Additive only: new columns default to empty, nothing is dropped or rewritten. Safe to run twice.

-- Where a person first came from (Instagram, Google, a campaign link...). `channel` is the simple
-- label the dashboard groups by; `attribution` keeps the raw first-visit details (utm_*, referrer host,
-- landing path, first-seen date). Never holds names, emails or other personal details.
alter table public.profiles          add column if not exists channel text not null default '';
alter table public.profiles          add column if not exists attribution jsonb not null default '{}'::jsonb;
alter table public.orders            add column if not exists channel text not null default '';
alter table public.orders            add column if not exists attribution jsonb not null default '{}'::jsonb;
alter table public.retreat_enquiries add column if not exists channel text not null default '';
alter table public.retreat_enquiries add column if not exists attribution jsonb not null default '{}'::jsonb;

-- The floating Contact Us form (name, email, date of birth) used to only open WhatsApp. It now saves here first.
create table if not exists public.contact_leads (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  name text not null,
  email text not null default '',
  phone text not null default '',
  dob date,
  form text not null default 'contact_us',
  contact_consent boolean not null default false,
  marketing_consent boolean not null default false,
  consent_text text not null default '',
  channel text not null default '',
  attribution jsonb not null default '{}'::jsonb,
  status text not null default 'new' check (status in ('new', 'replied', 'customer', 'closed')),
  admin_notes text not null default '',
  status_changed_at timestamptz,
  status_changed_by text not null default ''
);
create index if not exists contact_leads_created_idx on public.contact_leads (created_at desc);
create index if not exists contact_leads_email_idx on public.contact_leads (lower(email));
alter table public.contact_leads enable row level security;  -- no policies: only the back office (service role) reads it

create index if not exists email_log_created_idx on public.email_log (created_at desc);
create index if not exists profiles_created_idx on public.profiles (created_at desc);
