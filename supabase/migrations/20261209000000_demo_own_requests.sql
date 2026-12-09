-- GovernedDesk week 12: in the shared demo company, each visitor sees only their own requests.
--
-- Why: demo visitors are strangers to each other. With the week 6 policies every member of a company
-- reads every request in it, which is right for a real support team (one shared queue) but means a
-- demo visitor reads whatever other visitors typed, and can decide on their refunds.
-- Now, in a company with is_demo, a member reads only requests they created, and only decisions
-- on those requests. Normal companies are unchanged. The API reads requests as the user (RLS), so
-- the Assist page, the Approvals page, Realtime updates, refresh and decisions all follow this.
-- The backend (secret key) still sees everything, so webhooks and the Ops link work as before.

create or replace function private.is_demo(cid uuid)
returns boolean
language sql stable security definer set search_path = ''
as $$
  select coalesce((select c.is_demo from public.companies c where c.id = cid), false);
$$;

revoke all on function private.is_demo(uuid) from public;
grant execute on function private.is_demo(uuid) to authenticated;

drop policy assist_requests_select on public.assist_requests;
create policy assist_requests_select on public.assist_requests
  for select to authenticated
  using (
    private.is_member(company_id)
    and (not private.is_demo(company_id) or created_by = (select auth.uid()))
  );

drop policy decisions_select on public.decisions;
create policy decisions_select on public.decisions
  for select to authenticated
  using (
    private.is_member(company_id)
    and (
      not private.is_demo(company_id)
      or exists (select 1 from public.assist_requests r
                 where r.id = request_id and r.created_by = (select auth.uid()))
    )
  );
