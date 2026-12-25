-- One request to talk, from the first message until a time is agreed. Shared by the chat, the
-- two agents, the guest page and the calendar. Named as in the technical spec.
-- Once people(id) exists, add:
--   alter table moments add foreign key (person_id) references people (id) on delete cascade;

create table moments (
  id uuid primary key,
  asker_id uuid not null references auth.users (id) on delete cascade,
  -- The other person, in the asker's circle, and their account if they use the app.
  person_id uuid not null,
  other_id uuid references auth.users (id) on delete cascade,
  minutes integer not null check (minutes between 5 and 240),
  way text not null check (way in ('meet', 'phone')),
  -- When the asker would like it to be, as [{"start": ..., "end": ...}], and the times offered.
  windows jsonb not null,
  options timestamptz[] not null check (cardinality(options) <= 3),
  -- What the asker said, sent along with the question.
  thought_id uuid unique references thoughts (id) on delete set null,
  state text not null check
    (state in ('looking', 'asking', 'suggesting', 'agreed', 'closed', 'withdrawn')),
  chosen_start timestamptz,
  join_url text,
  expires_at timestamptz not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check ((state = 'agreed') = (chosen_start is not null))
);

create index moments_by_asker on moments (asker_id, created_at desc);
create index moments_by_other on moments (other_id, created_at desc) where other_id is not null;

-- Both people may read it. Only the server writes, so nobody can agree for someone else.
alter table moments enable row level security;
revoke all on moments from anon, authenticated;
grant select on moments to authenticated;
create policy "the two people" on moments for select to authenticated
  using ((select auth.uid()) in (asker_id, other_id));
