-- The parts of Supabase our migrations lean on, for a plain Postgres. Never run it on Supabase.
do $$ begin
  if not exists (select from pg_roles where rolname = 'authenticated') then
    create role authenticated; create role anon;
  end if;
end $$;
create schema auth;
create table auth.users (id uuid primary key);
create function auth.uid() returns uuid language sql stable as
  $$ select (nullif(current_setting('request.jwt.claims', true), '')::json ->> 'sub')::uuid $$;
grant usage on schema auth, public to authenticated, anon;
create schema storage;
create table storage.buckets (id text primary key, name text, public boolean);
