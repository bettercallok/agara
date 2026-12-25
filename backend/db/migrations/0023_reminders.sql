-- "Remind me to call X" rows. Fires once, by one of two conditions:
--   next_free : when the user is in a free calendar slot outside quiet hours.
--   at_time   : at a specific instant.
-- When it fires, the scheduler creates a nudges row (and a CallCard), then
-- marks this reminder 'fired'.

create table reminders (
  id uuid primary key,
  owner_id uuid not null references auth.users (id) on delete cascade,
  person_id uuid not null,
  person_name text not null,
  condition text not null check (condition in ('next_free', 'at_time')),
  at timestamptz,
  state text not null check (state in ('pending', 'fired', 'cancelled')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  -- at_time must have a time; next_free must not.
  check ((condition = 'at_time') = (at is not null))
);

create index reminders_pending_by_owner on reminders (owner_id)
  where state = 'pending';

alter table reminders enable row level security;
revoke all on reminders from anon, authenticated;
grant select on reminders to authenticated;
create policy "own reminders" on reminders for select to authenticated
  using ((select auth.uid()) = owner_id);
