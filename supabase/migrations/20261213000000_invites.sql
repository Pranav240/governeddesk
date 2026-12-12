-- Upgrade phase 4: Google sign-in (decision D6: no access until invited).
-- A user who signed up with Google (or any provider other than email/password) cannot create a company
-- or join the demo. They get in only through an invite an admin made for their exact, confirmed email.
-- Email/password users keep the old onboarding (create a company, or join the demo).

-------------------------------------------------------------------------------
-- 1. Who is invite-only: the provider the account was first created with (auth.users, not the token).
--    Linking Google to an existing email account later keeps provider = 'email'.
-------------------------------------------------------------------------------
create or replace function private.invite_only()
returns boolean
language sql stable security definer set search_path = ''
as $$
  select coalesce(
    (select u.raw_app_meta_data ->> 'provider' from auth.users u where u.id = (select auth.uid())),
    'email'
  ) <> 'email';
$$;

revoke all on function private.invite_only() from public;
grant execute on function private.invite_only() to authenticated;

-------------------------------------------------------------------------------
-- 2. Invites. Admins of a company read, create (through create_invite) and delete them.
--    The invited person never reads this table: my_invites() shows only invites for their own email.
-------------------------------------------------------------------------------
create table public.invites (
  id           uuid primary key default gen_random_uuid(),
  company_id   uuid not null references public.companies(id) on delete cascade,
  email        text not null check (email = lower(email) and email ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'
                                    and char_length(email) <= 254),
  role         public.member_role not null default 'agent',
  invited_by   uuid references auth.users(id) on delete set null,
  created_at   timestamptz not null default now(),
  expires_at   timestamptz not null default now() + interval '7 days',
  accepted_at  timestamptz,
  accepted_by  uuid references auth.users(id) on delete set null
);
-- One open invite per email per company.
create unique index invites_open_idx on public.invites (company_id, email) where accepted_at is null;
create index invites_email_idx on public.invites (email) where accepted_at is null;

alter table public.invites enable row level security;
revoke all on public.invites from anon, authenticated;
grant select, delete on public.invites to authenticated;
grant all on public.invites to service_role;

create policy invites_select on public.invites
  for select to authenticated
  using (private.has_role(company_id, array['admin']::public.member_role[]));

create policy invites_delete on public.invites
  for delete to authenticated
  using (private.has_role(company_id, array['admin']::public.member_role[]));

-------------------------------------------------------------------------------
-- 3. RPCs
-------------------------------------------------------------------------------
-- Admin invites an email. Replaces an open invite for the same email (new role, new expiry).
create or replace function public.create_invite(cid uuid, invite_email text, invite_role public.member_role)
returns uuid
language plpgsql security definer set search_path = ''
as $$
declare
  e text := lower(btrim(invite_email));
  new_id uuid;
begin
  if (select auth.uid()) is null then
    raise exception 'not signed in';
  end if;
  if not private.has_role(cid, array['admin']::public.member_role[]) then
    raise exception 'only an admin of this company can invite';
  end if;
  if exists (select 1 from public.memberships m join auth.users u on u.id = m.user_id
             where m.company_id = cid and lower(u.email) = e) then
    raise exception 'that person is already in this company';
  end if;

  delete from public.invites i where i.company_id = cid and i.email = e and i.accepted_at is null;
  insert into public.invites (company_id, email, role, invited_by)
  values (cid, e, invite_role, (select auth.uid()))
  returning id into new_id;
  return new_id;
end;
$$;

-- Open, unexpired invites for the caller's own confirmed email, with the company name
-- (the caller is not a member yet, so RLS would hide the company).
create or replace function public.my_invites()
returns table (id uuid, company_name text, role public.member_role, expires_at timestamptz)
language sql stable security definer set search_path = ''
as $$
  select i.id, c.name, i.role, i.expires_at
  from public.invites i
  join public.companies c on c.id = i.company_id
  join auth.users u on u.id = (select auth.uid())
  where u.email_confirmed_at is not null
    and i.email = lower(u.email)
    and i.accepted_at is null
    and i.expires_at > now()
  order by i.created_at;
$$;

-- Accept an invite: only for the caller's own confirmed email, once, before it expires.
create or replace function public.accept_invite(invite_id uuid)
returns uuid
language plpgsql security definer set search_path = ''
as $$
declare
  inv public.invites%rowtype;
  me_email text;
  me_confirmed timestamptz;
begin
  if (select auth.uid()) is null then
    raise exception 'not signed in';
  end if;
  select lower(u.email), u.email_confirmed_at into me_email, me_confirmed
    from auth.users u where u.id = (select auth.uid());

  -- Lock the row so two parallel accepts cannot both pass.
  select * into inv from public.invites i where i.id = invite_id for update;
  -- Same message for "no such invite" and "not yours": do not reveal that an invite exists.
  if not found or me_confirmed is null or inv.email <> me_email then
    raise exception 'invite not found';
  end if;
  if inv.accepted_at is not null then
    raise exception 'invite already used';
  end if;
  if inv.expires_at <= now() then
    raise exception 'invite expired';
  end if;

  insert into public.memberships (company_id, user_id, role)
  values (inv.company_id, (select auth.uid()), inv.role)
  on conflict (company_id, user_id) do nothing;

  update public.invites
     set accepted_at = now(), accepted_by = (select auth.uid())
   where id = inv.id;
  return inv.company_id;
end;
$$;

revoke all on function public.create_invite(uuid, text, public.member_role) from public, anon;
revoke all on function public.my_invites() from public, anon;
revoke all on function public.accept_invite(uuid) from public, anon;
grant execute on function public.create_invite(uuid, text, public.member_role) to authenticated;
grant execute on function public.my_invites() to authenticated;
grant execute on function public.accept_invite(uuid) to authenticated;

-------------------------------------------------------------------------------
-- 4. Invite-only users cannot create a company or join the demo.
--    Bodies are the same as in 20261127000000_foundation.sql and 20261207000000_demo_company.sql,
--    plus the invite_only() check.
-------------------------------------------------------------------------------
create or replace function public.create_company(company_name text)
returns uuid
language plpgsql security definer set search_path = ''
as $$
declare
  new_id uuid;
  max_companies constant int := 3;
begin
  if (select auth.uid()) is null then
    raise exception 'not signed in';
  end if;
  if private.invite_only() then
    raise exception 'ask your admin for an invite';
  end if;

  -- Lock per user so two parallel calls cannot both pass the count check.
  perform pg_advisory_xact_lock(hashtextextended((select auth.uid())::text, 0));

  if (select count(*) from public.memberships m
      where m.user_id = (select auth.uid()) and m.role = 'admin') >= max_companies then
    raise exception 'company limit reached (max %)', max_companies;
  end if;

  insert into public.companies (name) values (company_name)
  returning id into new_id;

  insert into public.memberships (company_id, user_id, role)
  values (new_id, (select auth.uid()), 'admin');

  return new_id;
end;
$$;

create or replace function public.join_demo_company(cid uuid)
returns uuid
language plpgsql security definer set search_path = ''
as $$
begin
  if (select auth.uid()) is null then
    raise exception 'not signed in';
  end if;
  if private.invite_only() then
    raise exception 'ask your admin for an invite';
  end if;
  if not exists (select 1 from public.companies c where c.id = cid and c.is_demo) then
    raise exception 'not a demo company';
  end if;
  if exists (select 1 from public.memberships m
             where m.user_id = (select auth.uid()) and m.company_id <> cid) then
    raise exception 'already in a company';
  end if;

  insert into public.memberships (company_id, user_id, role)
  values (cid, (select auth.uid()), 'approver')
  on conflict (company_id, user_id) do nothing;

  return cid;
end;
$$;
