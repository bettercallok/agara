-- Google Calendar OAuth tokens, keyed by auth.users. One row per connected
-- account. The refresh_token lets the server mint fresh access tokens; the
-- access_token column is a cache so we don't refresh on every freeBusy call.
-- `email` is the Google account's address, stored only to add the other person
-- as an attendee on booked events (SRS flow B, Meet link).
--
-- Only the server writes these rows (service role). RLS stops anyone else
-- from reading or changing their own calendar connection through the API.

create table calendar_accounts (
  user_id uuid primary key references auth.users (id) on delete cascade,
  provider text not null check (provider in ('google')),
  email text,
  refresh_token text not null,
  access_token text,
  expires_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index calendar_accounts_by_email on calendar_accounts (email)
  where email is not null;

alter table calendar_accounts enable row level security;
revoke all on calendar_accounts from anon, authenticated;
-- The server (service_role) reads and writes. Users never see their refresh
-- token; they see "connected: yes/no" through an API endpoint only.
