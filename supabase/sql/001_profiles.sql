-- ============================================================================
-- RE:Flow Sprint 4 — User Profiles, Validation Checks, Trigger & Own-Row RLS
-- ============================================================================
-- Run this script directly in the Supabase Dashboard -> SQL Editor.
-- Do NOT add this file to Alembic migrations (it depends on Supabase Auth
-- schema/table auth.users).
-- Safe to re-run (idempotent).
-- ============================================================================

-- 1. User profiles table (stores editable profile info only — NEVER roles).
--    Roles live exclusively in public.user_roles (see 002_roles_and_rls.sql).
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  full_name text not null,
  organisation text not null,
  job_title text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint chk_profiles_full_name_len
    check (char_length(btrim(full_name)) between 2 and 80),
  constraint chk_profiles_organisation_len
    check (char_length(btrim(organisation)) between 2 and 120),
  constraint chk_profiles_job_title_allowed
    check (job_title in ('Planner', 'Procurement', 'Operations', 'Warehouse', 'Other'))
);

comment on table public.profiles is
  'User profile details linked 1:1 with auth.users. Application roles are never stored here.';

-- 2. Keep updated_at current on every update.
create or replace function public.set_profiles_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

drop trigger if exists trg_profiles_set_updated_at on public.profiles;
create trigger trg_profiles_set_updated_at
  before update on public.profiles
  for each row
  execute function public.set_profiles_updated_at();

-- 3. Auto-create a profile row when a new user signs up in auth.users.
--    Reads only full_name, organisation, and job_title from signup metadata.
--    NEVER reads role from raw_user_meta_data (users can edit metadata).
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
  _full_name text;
  _organisation text;
  _job_title text;
  _email_prefix text;
begin
  _full_name := btrim(coalesce(new.raw_user_meta_data ->> 'full_name', ''));
  if char_length(_full_name) < 2 or char_length(_full_name) > 80 then
    _email_prefix := btrim(split_part(coalesce(new.email, ''), '@', 1));
    if char_length(_email_prefix) >= 2 then
      _full_name := left(_email_prefix, 80);
    else
      _full_name := 'New User';
    end if;
  end if;

  _organisation := btrim(coalesce(new.raw_user_meta_data ->> 'organisation', ''));
  if char_length(_organisation) < 2 or char_length(_organisation) > 120 then
    _organisation := 'Unspecified';
  end if;

  _job_title := btrim(coalesce(new.raw_user_meta_data ->> 'job_title', ''));
  if _job_title not in ('Planner', 'Procurement', 'Operations', 'Warehouse', 'Other') then
    _job_title := 'Other';
  end if;

  insert into public.profiles (id, full_name, organisation, job_title)
  values (new.id, _full_name, _organisation, _job_title)
  on conflict (id) do nothing;

  return new;
end;
$$;

revoke execute
  on function public.handle_new_user()
  from authenticated, anon, public;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row
  execute function public.handle_new_user();

-- 4. Permissions & Row-Level Security (own-row access only).
revoke all on table public.profiles from anon, public;
grant select, insert, update on table public.profiles to authenticated;

alter table public.profiles enable row level security;

drop policy if exists "Users can view own profile" on public.profiles;
create policy "Users can view own profile"
  on public.profiles
  for select
  to authenticated
  using ((select auth.uid()) = id);

drop policy if exists "Users can insert own profile" on public.profiles;
create policy "Users can insert own profile"
  on public.profiles
  for insert
  to authenticated
  with check ((select auth.uid()) = id);

drop policy if exists "Users can update own profile" on public.profiles;
create policy "Users can update own profile"
  on public.profiles
  for update
  to authenticated
  using ((select auth.uid()) = id)
  with check ((select auth.uid()) = id);
