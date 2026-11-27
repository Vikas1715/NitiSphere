-- Run ONCE in the Supabase SQL Editor AFTER `alembic upgrade head` has created the tables.

-- 1) Private storage bucket for uploaded documents and generated reports
insert into storage.buckets (id, name, public)
values ('ria-files', 'ria-files', false)
on conflict (id) do update set public = false;

-- 2) Lock down the tables for the Supabase auto-generated REST API (PostgREST).
--    The FastAPI backend connects directly as the database owner (bypasses RLS) and enforces permissions itself.
--    With RLS enabled and NO policies, the public anon/authenticated API roles cannot read or write any row.
do $$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public' and tablename <> 'alembic_version' loop
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;
revoke all on all tables in schema public from anon, authenticated;
