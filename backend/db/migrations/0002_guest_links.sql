-- Links that open one thought without an account. Needs 0001_thoughts.sql.
-- Proposed by Om. A guest link for plans can add its own nullable target column.

create table guest_links (
  id uuid primary key,
  -- SHA-256 of the token. The token itself is only ever in the link.
  token_hash text not null unique,
  owner_id uuid not null references auth.users (id) on delete cascade,
  thought_id uuid not null references thoughts (id) on delete cascade,
  expires_at timestamptz not null,
  revoked_at timestamptz,
  created_at timestamptz not null default now()
);

create index guest_links_by_thought on guest_links (thought_id);

-- Server only: row rules are on, and there is no policy that lets anyone in.
alter table guest_links enable row level security;
revoke all on guest_links from anon, authenticated;
