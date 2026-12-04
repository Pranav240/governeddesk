-- GovernedDesk, week 8: daily caps on model calls, so a public URL cannot spend all the
-- Anthropic credits.
--
-- Who writes what:
--   - Only the API, with the secret key. Users cannot read or write this table, so they cannot
--     see other users' usage or reset their own count.
--   - The API calls reserve_model_call() before every model-calling request (/ask, /assist).
--     It checks the caller's calls today, all spend today and all spend in total, and adds a
--     row in the same transaction. After the call the API writes the real cost on that row.
--   - Calls in flight count as 0 until their cost is written, so parallel calls can pass the
--     check together and overshoot a cap by a few calls (cents). Fine for a pilot.

create table public.model_usage (
  id          bigint generated always as identity primary key,
  -- set null, not cascade: spend must stay counted after a user or company is deleted
  -- (the eval and RLS tests delete their throwaway users).
  user_id     uuid references auth.users(id) on delete set null,
  company_id  uuid references public.companies(id) on delete set null,
  route       text not null check (route in ('ask', 'assist')),
  cost_usd    numeric(10, 6) not null default 0 check (cost_usd >= 0),
  created_at  timestamptz not null default now()
);

create index model_usage_created_at on public.model_usage (created_at);
create index model_usage_user_day on public.model_usage (user_id, created_at);

alter table public.model_usage enable row level security;
revoke all on public.model_usage from anon, authenticated;
grant all on public.model_usage to service_role;
-- No policy for users: RLS on and no grant means no access.

-- Days are UTC. Returns {ok: true, id} or {ok: false, reason}.
create or replace function public.reserve_model_call(
  p_user uuid, p_company uuid, p_route text,
  p_user_daily_calls int, p_daily_usd numeric, p_total_usd numeric
)
returns jsonb
language plpgsql set search_path = ''
as $$
declare
  day_start  timestamptz := date_trunc('day', now() at time zone 'utc') at time zone 'utc';
  user_calls int;
  spent_day  numeric;
  spent_all  numeric;
  new_id     bigint;
begin
  -- One reservation at a time, so two requests cannot both take the last call.
  perform pg_advisory_xact_lock(hashtext('public.model_usage'));

  select count(*) into user_calls from public.model_usage
    where user_id = p_user and created_at >= day_start;
  if user_calls >= p_user_daily_calls then
    return jsonb_build_object('ok', false, 'reason', 'user_daily_calls');
  end if;

  select coalesce(sum(cost_usd), 0) into spent_day from public.model_usage where created_at >= day_start;
  if spent_day >= p_daily_usd then
    return jsonb_build_object('ok', false, 'reason', 'daily_budget');
  end if;

  select coalesce(sum(cost_usd), 0) into spent_all from public.model_usage;
  if spent_all >= p_total_usd then
    return jsonb_build_object('ok', false, 'reason', 'total_budget');
  end if;

  insert into public.model_usage (user_id, company_id, route) values (p_user, p_company, p_route)
    returning id into new_id;
  return jsonb_build_object('ok', true, 'id', new_id);
end;
$$;

revoke execute on function public.reserve_model_call(uuid, uuid, text, int, numeric, numeric)
  from public, anon, authenticated;
grant execute on function public.reserve_model_call(uuid, uuid, text, int, numeric, numeric) to service_role;
