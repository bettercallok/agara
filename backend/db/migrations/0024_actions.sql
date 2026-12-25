-- The propose-confirm-execute ledger. Every agent write goes here first as
-- 'proposed' with a human-readable confirm_text; `arguments` is the exact
-- payload the executor will receive. The user taps Yes → state becomes
-- 'confirmed' and the result of the executor is stored. This is the single
-- audit trail for all agent-initiated writes (SRS §4).

create table actions (
  id uuid primary key,
  owner_id uuid not null references auth.users (id) on delete cascade,
  tool text not null,
  arguments jsonb not null,
  state text not null check (state in ('proposed', 'confirmed', 'expired', 'rejected')),
  confirm_text text,
  result jsonb,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null,
  -- A result only exists once the action has been confirmed.
  check ((result is not null) <= (state = 'confirmed'))
);

create index actions_proposed_by_owner on actions (owner_id, created_at desc)
  where state = 'proposed';

alter table actions enable row level security;
revoke all on actions from anon, authenticated;
grant select on actions to authenticated;
create policy "own actions" on actions for select to authenticated
  using ((select auth.uid()) = owner_id);
