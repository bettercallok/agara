-- One "please call this person" entry, surfaced to the user as a CallCard in
-- their chat (via Om's `tell`). The scheduler writes rows here; the state
-- transitions as the user opens / acts / dismisses the card.
--
-- Named 'nudges' even though the user-facing word is "call": the SRS and the
-- scheduler both call these nudges, and rhythm/cooldown logic reads this
-- table to decide whether to nudge again.
--
-- Once people(id) lands (Vaishnavi, migration 0010-0019 range), add:
--   alter table nudges add foreign key (person_id) references people (id) on delete cascade;

create table nudges (
  id uuid primary key,
  owner_id uuid not null references auth.users (id) on delete cascade,
  person_id uuid not null,
  person_name text not null,
  reason text not null,
  state text not null check (state in ('pending', 'opened', 'acted', 'dismissed')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index nudges_by_owner on nudges (owner_id, created_at desc);
create index nudges_by_owner_person on nudges (owner_id, person_id, created_at desc);

alter table nudges enable row level security;
revoke all on nudges from anon, authenticated;
grant select on nudges to authenticated;
create policy "own nudges" on nudges for select to authenticated
  using ((select auth.uid()) = owner_id);
