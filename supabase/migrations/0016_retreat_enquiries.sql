-- Retreat enquiries: the CRM record for everyone who asks about a retreat.
-- Filled by the website form (POST /retreat-enquiries) and by admins logging WhatsApp / email / phone
-- enquiries (POST /admin/retreat-enquiries). Later Mira and Make.com feed the same table.
-- All reads and writes go through the API with the service-role key; RLS is on with no policies.

create table if not exists public.retreat_enquiries (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),

  -- who
  name text not null,
  email text not null default '',
  phone text not null default '',
  country text not null default '',
  language text not null default '',          -- e.g. 'en'; for Mira's multilingual calls later

  -- what they asked
  retreat text not null default 'rishikesh-10-day',
  preferred_dates text not null default '',   -- free text: "March 2027", "any time in spring"
  guests integer check (guests is null or guests between 1 and 50),
  room text not null default '' check (room in ('', 'twin', 'private', 'unsure')),
  message text not null default '',

  -- where it came from and consent
  source text not null default 'website' check (source in ('website', 'whatsapp', 'email', 'phone', 'mira', 'make', 'other')),
  contact_consent boolean not null default false,     -- may we contact them about this enquiry
  marketing_consent boolean not null default false,   -- separate opt-in for news; never assumed
  consent_text text not null default '',              -- the exact wording they agreed to

  -- follow-up
  status text not null default 'new' check (status in ('new', 'replied', 'booked', 'closed')),
  admin_notes text not null default '',
  status_changed_at timestamptz,
  status_changed_by text not null default '',
  acknowledged_at timestamptz,    -- thank-you email to the guest went out
  notified_at timestamptz,        -- the team notification went out

  constraint retreat_enquiries_contact check (email <> '' or phone <> '')
);
create index if not exists retreat_enquiries_status_idx on public.retreat_enquiries (status, created_at desc);
create index if not exists retreat_enquiries_created_idx on public.retreat_enquiries (created_at desc);
create index if not exists retreat_enquiries_email_idx on public.retreat_enquiries (lower(email));
alter table public.retreat_enquiries enable row level security;
