-- A person, and how their own agent behaves. One row each, made when they finish setting up.

create table profiles (
  user_id uuid primary key references auth.users (id) on delete cascade,
  name text not null check (char_length(name) between 1 and 40),
  agent_name text not null check (char_length(agent_name) between 1 and 24),
  language text not null,
  -- Only as they set it. Hindi verbs change with the speaker.
  gender text check (gender in ('Male', 'Female')),
  phone text,
  time_zone text not null,
  -- When the agent leaves them alone. The same time twice means never.
  quiet_from time not null,
  quiet_until time not null,
  -- When they agreed that Sarvam may process what they say and write.
  sarvam_agreed_at timestamptz not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Only the server writes, so that every change is checked first.
alter table profiles enable row level security;
revoke all on profiles from anon, authenticated;
grant select on profiles to authenticated;
create policy "only the owner" on profiles for select to authenticated
  using (user_id = (select auth.uid()));
