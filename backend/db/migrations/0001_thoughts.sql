-- Thoughts: voice notes, photos and lines, and the replies to them.
-- Proposed by Om for the shared schema. Once people(id) exists, add:
--   alter table thoughts add foreign key (person_id) references people (id) on delete cascade;

create table thoughts (
  id uuid primary key,
  owner_id uuid not null references auth.users (id) on delete cascade,
  person_id uuid not null,
  from_side text not null check (from_side in ('me', 'them')),
  reply_to uuid references thoughts (id) on delete cascade,
  kind text not null check (kind in ('voice', 'photo', 'text')),
  voice_path text,
  duration_ms integer check (duration_ms > 0),
  photo_path text,
  words text,
  words_language text,
  translation text,
  listener_language text,
  read_aloud_path text,
  words_state text not null check (words_state in ('pending', 'ready', 'partial', 'failed')),
  revision integer not null default 1,
  sent_at timestamptz,
  opened_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  check ((from_side = 'them') = (reply_to is not null)),
  check (kind <> 'voice' or voice_path is not null),
  check (kind <> 'photo' or photo_path is not null),
  check (kind <> 'text' or words is not null)
);

create index thoughts_by_person on thoughts (owner_id, person_id, created_at desc);
create index thoughts_replies on thoughts (reply_to) where reply_to is not null;

alter table thoughts enable row level security;
revoke all on thoughts from anon, authenticated;
grant select, insert, update, delete on thoughts to authenticated;

create policy "only the owner" on thoughts for all to authenticated
  using (owner_id = (select auth.uid()))
  with check (owner_id = (select auth.uid()));

-- Private storage. The server reads and writes it, and hands out links that last 10 minutes.
insert into storage.buckets (id, name, public) values ('thoughts', 'thoughts', false)
  on conflict (id) do nothing;
