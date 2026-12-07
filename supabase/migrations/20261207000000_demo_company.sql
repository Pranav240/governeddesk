-- GovernedDesk week 11: a shared demo company, so visitors can try approvals on the live site.
--
-- Why: the Ops agent serves one tenant (its fake shop), and ops_links.ops_tenant_id is unique, so
-- only one company can be linked to it. Linking every company to the shop would let one company
-- see what another did to the same orders. Instead there is one demo company, linked to the shop,
-- that visitors join as approvers. Isolation stays per company: demo members share the demo
-- company's data by design, and still see nothing of any other company.
--
--   - companies.is_demo marks it. Only the owner sets it (secret key): users may update a
--     company's name only (column grant), so an admin cannot turn their company into a demo.
--   - join_demo_company(cid) adds the caller as an approver of a demo company. Approvers can read
--     documents and decide on requests; they cannot upload, edit or delete documents.
--   - Only users with no other company may join, because the app shows the user's first company.
--   - demo_company_id() returns the oldest demo company, for the onboarding page.

alter table public.companies add column is_demo boolean not null default false;

-- Users may rename (admins only, by policy) but not change is_demo.
revoke update on public.companies from authenticated;
grant update (name) on public.companies to authenticated;

create or replace function public.demo_company_id()
returns uuid
language sql stable security definer set search_path = ''
as $$
  select c.id from public.companies c where c.is_demo order by c.created_at limit 1;
$$;

create or replace function public.join_demo_company(cid uuid)
returns uuid
language plpgsql security definer set search_path = ''
as $$
begin
  if (select auth.uid()) is null then
    raise exception 'not signed in';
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

revoke all on function public.demo_company_id() from public, anon;
revoke all on function public.join_demo_company(uuid) from public, anon;
grant execute on function public.demo_company_id() to authenticated;
grant execute on function public.join_demo_company(uuid) to authenticated;
