-- Upgrade phase 5: plans and payments (Razorpay test mode; Stripe is invite-only in India).
-- Each company has a plan. reserve_model_call() gains a per-company daily spend cap from its plan
-- (before this, only per-user calls and all-company spend were capped).
-- Payments: the API creates a Razorpay order (billing_orders), and a paid order upgrades the company,
-- once: apply_paid_order() is idempotent by event id and by order status.
-- Users never write any of this. Admins read their own company's orders; nobody reads events.

-------------------------------------------------------------------------------
-- 1. Plans
-------------------------------------------------------------------------------
create table public.plan_limits (
  plan         text primary key check (plan in ('free', 'pro')),
  daily_usd    numeric(10, 4) not null check (daily_usd >= 0),
  price_paise  integer not null check (price_paise >= 0)  -- INR, smallest unit (Razorpay amount)
);
insert into public.plan_limits (plan, daily_usd, price_paise) values
  ('free', 0.10, 0),
  ('pro', 1.00, 49900);

alter table public.plan_limits enable row level security;
revoke all on public.plan_limits from anon, authenticated;
grant select on public.plan_limits to authenticated;   -- prices and caps are public to signed-in users
grant all on public.plan_limits to service_role;
create policy plan_limits_select on public.plan_limits for select to authenticated using (true);

-- Users may update only companies.name (column grant, migration 20261207000000), so not this.
alter table public.companies
  add column plan text not null default 'free' references public.plan_limits(plan);

-------------------------------------------------------------------------------
-- 2. Orders and events (written only by the API with the secret key)
-------------------------------------------------------------------------------
create table public.billing_orders (
  order_id      text primary key,                 -- Razorpay order id (order_...)
  company_id    uuid not null references public.companies(id) on delete cascade,
  plan          text not null references public.plan_limits(plan),
  amount_paise  integer not null check (amount_paise > 0),
  created_by    uuid references auth.users(id) on delete set null,
  status        text not null default 'created' check (status in ('created', 'paid')),
  payment_id    text,
  created_at    timestamptz not null default now(),
  paid_at       timestamptz
);
create index billing_orders_company_idx on public.billing_orders (company_id);

-- One row per payment event we handled; the primary key makes a repeat a no-op.
-- event_id: Razorpay's X-Razorpay-Event-Id for webhooks, "verify:<payment id>" for the checkout handler.
create table public.billing_events (
  event_id     text primary key,
  event_type   text not null,
  order_id     text,
  result       text not null,   -- upgraded | already_paid | unknown_order | amount_mismatch
  received_at  timestamptz not null default now()
);

alter table public.billing_orders enable row level security;
alter table public.billing_events enable row level security;
revoke all on public.billing_orders, public.billing_events from anon, authenticated;
grant select on public.billing_orders to authenticated;
grant all on public.billing_orders, public.billing_events to service_role;
-- billing_events: no grant and no policy for users.

create policy billing_orders_select on public.billing_orders
  for select to authenticated
  using (private.has_role(company_id, array['admin']::public.member_role[]));

-------------------------------------------------------------------------------
-- 3. Apply a paid order, exactly once
-------------------------------------------------------------------------------
create or replace function public.apply_paid_order(
  p_event_id text, p_event_type text, p_order_id text, p_payment_id text, p_amount_paise integer
)
returns text
language plpgsql set search_path = ''
as $$
declare
  ord public.billing_orders%rowtype;
  res text;
begin
  -- A repeat of an event we already handled changes nothing.
  insert into public.billing_events (event_id, event_type, order_id, result)
  values (p_event_id, p_event_type, p_order_id, 'pending')
  on conflict (event_id) do nothing;
  if not found then
    return 'duplicate_event';
  end if;

  select * into ord from public.billing_orders o where o.order_id = p_order_id for update;
  if not found then
    res := 'unknown_order';
  elsif ord.amount_paise <> p_amount_paise then
    res := 'amount_mismatch';
  elsif ord.status = 'paid' then
    res := 'already_paid';          -- e.g. the checkout handler came first, then the webhook
  else
    update public.billing_orders
       set status = 'paid', payment_id = p_payment_id, paid_at = now()
     where order_id = ord.order_id;
    update public.companies set plan = ord.plan where id = ord.company_id;
    res := 'upgraded';
  end if;

  update public.billing_events set result = res where event_id = p_event_id;
  return res;
end;
$$;

revoke execute on function public.apply_paid_order(text, text, text, text, integer) from public, anon, authenticated;
grant execute on function public.apply_paid_order(text, text, text, text, integer) to service_role;

-------------------------------------------------------------------------------
-- 4. reserve_model_call: same as 20261204000000_model_usage.sql, plus the company's daily cap
--    from its plan (checked after the per-user count, before all-company spend).
-------------------------------------------------------------------------------
create or replace function public.reserve_model_call(
  p_user uuid, p_company uuid, p_route text,
  p_user_daily_calls int, p_daily_usd numeric, p_total_usd numeric
)
returns jsonb
language plpgsql set search_path = ''
as $$
declare
  day_start     timestamptz := date_trunc('day', now() at time zone 'utc') at time zone 'utc';
  user_calls    int;
  company_cap   numeric;
  spent_company numeric;
  spent_day     numeric;
  spent_all     numeric;
  new_id        bigint;
begin
  -- One reservation at a time, so two requests cannot both take the last call.
  perform pg_advisory_xact_lock(hashtext('public.model_usage'));

  select count(*) into user_calls from public.model_usage
    where user_id = p_user and created_at >= day_start;
  if user_calls >= p_user_daily_calls then
    return jsonb_build_object('ok', false, 'reason', 'user_daily_calls');
  end if;

  select pl.daily_usd into company_cap
    from public.companies c join public.plan_limits pl on pl.plan = c.plan
   where c.id = p_company;
  if company_cap is not null then
    select coalesce(sum(cost_usd), 0) into spent_company from public.model_usage
      where company_id = p_company and created_at >= day_start;
    if spent_company >= company_cap then
      return jsonb_build_object('ok', false, 'reason', 'company_daily_budget');
    end if;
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

create index if not exists model_usage_company_day on public.model_usage (company_id, created_at);
