-- What we have spent on Sarvam each day, so a leaked link or a loop cannot run up a bill.

create table ai_spend (
  day date primary key,
  paise integer not null check (paise >= 0)
);

-- Server only: row rules are on, and there is no policy that lets anyone in.
alter table ai_spend enable row level security;
revoke all on ai_spend from anon, authenticated;
