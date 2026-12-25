-- One call the user started. Not every call becomes a Moment (asker/other
-- agreement) — a user may also ring someone out of their own chat via a
-- CallCard. `talked` records what they said on the RecordScreen afterwards.

create table call_logs (
  id uuid primary key,
  owner_id uuid not null references auth.users (id) on delete cascade,
  person_id uuid not null,
  person_name text not null,
  channel text not null check (channel in ('phone', 'whatsapp')),
  started_at timestamptz not null default now(),
  talked boolean
);

create index call_logs_by_owner on call_logs (owner_id, started_at desc);
create index call_logs_by_person on call_logs (owner_id, person_id, started_at desc);

alter table call_logs enable row level security;
revoke all on call_logs from anon, authenticated;
grant select on call_logs to authenticated;
create policy "own call logs" on call_logs for select to authenticated
  using ((select auth.uid()) = owner_id);
