-- The chat between a person and their own agent.

create table chat_messages (
  id uuid primary key,
  owner_id uuid not null references auth.users (id) on delete cascade,
  author text not null check (author in ('me', 'agent')),
  words text,
  voice_path text,
  duration_ms integer check (duration_ms > 0),
  -- What the agent shows, such as {"kind": "agreed", "moment_id": ...}.
  card jsonb,
  created_at timestamptz not null default now(),
  check ((author = 'agent') = (card is not null))
);

create index chat_messages_by_owner on chat_messages (owner_id, created_at desc);

-- Only the server writes. A card can point at a voice note from someone else, so a person who
-- could write their own cards could read notes that were never sent to them.
alter table chat_messages enable row level security;
revoke all on chat_messages from anon, authenticated;
grant select on chat_messages to authenticated;
create policy "only the owner" on chat_messages for select to authenticated
  using (owner_id = (select auth.uid()));
