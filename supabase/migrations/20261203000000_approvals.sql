-- GovernedDesk, week 6: agent requests, the link to the Ops Automation Agent, human decisions.
--
-- Who writes what:
--   - Users only READ these tables (members of the company). They never write them directly,
--     so nobody can fake an agent result, an Ops status or a decision.
--   - The API writes requests and decisions with the secret key, after checking the caller's
--     membership and role as the caller (RLS), the same way ingestion writes chunks.
--   - The webhook service writes Ops status updates with the secret key, after checking the
--     webhook's HMAC signature.
--   - ops_links is set by the owner with the secret key only. A company admin cannot link their
--     company to the Ops tenant, because the Ops agent serves one tenant and its data.

-------------------------------------------------------------------------------
-- 1. Tables
-------------------------------------------------------------------------------
create table public.ops_links (
  company_id     uuid primary key references public.companies(id) on delete cascade,
  ops_tenant_id  text not null unique check (char_length(ops_tenant_id) between 1 and 200),
  created_at     timestamptz not null default now()
);

create table public.assist_requests (
  id              uuid primary key default gen_random_uuid(),
  company_id      uuid not null references public.companies(id) on delete cascade,
  created_by      uuid references auth.users(id) on delete set null,
  text            text not null check (char_length(text) between 1 and 4000),
  customer_email  text check (customer_email is null or char_length(customer_email) between 3 and 320),
  route           text not null check (route in ('answer', 'ops', 'human')),
  status          text not null check (status in (
                    'answered', 'refused', 'needs_human', 'blocked',
                    'ops_needs_email', 'ops_not_linked', 'ops_send_failed',
                    'ops_queued', 'ops_running', 'ops_paused',
                    'ops_committed', 'ops_rejected', 'ops_failed')),
  answer          text,
  citations       jsonb not null default '[]'::jsonb,   -- [{id, title}]
  ops_summary     text,
  reason          text,
  ops_run_id      text unique,
  ops             jsonb,   -- latest Ops view: proposed_action, reason_for_pause, critic_notes, reply_text, executed
  cost_usd        numeric(10, 6),
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  unique (id, company_id)
);
create index assist_requests_company_idx on public.assist_requests (company_id, created_at desc);

-- One human decision per paused Ops run. Its id is the decision_id sent to the Ops agent, so a
-- retry after a network error resends the same decision and the Ops agent runs it once.
-- These rows (shown action, edit, outcome) are the preference data for week 7 tuning.
create table public.decisions (
  id               uuid primary key default gen_random_uuid(),
  request_id       uuid not null,
  company_id       uuid not null,
  ops_run_id       text not null unique,
  decision         text not null check (decision in ('approve', 'edit', 'reject')),
  proposed_action  jsonb not null,   -- exactly what the approver saw
  edited_args      jsonb,            -- edit only
  note             text check (note is null or char_length(note) <= 1000),
  decided_by       uuid references auth.users(id) on delete set null,
  sent             boolean not null default false,  -- the Ops agent accepted it
  created_at       timestamptz not null default now(),
  foreign key (request_id, company_id)
    references public.assist_requests (id, company_id) on delete cascade,
  check ((decision = 'edit') = (edited_args is not null))
);
create index decisions_company_idx on public.decisions (company_id, created_at desc);

-- Webhook events already handled, so a retried or replayed event changes nothing.
create table public.webhook_events (
  event_id     text primary key check (char_length(event_id) between 1 and 200),
  run_id       text not null,
  event_type   text not null,
  received_at  timestamptz not null default now()
);

create or replace function private.touch_updated_at()
returns trigger
language plpgsql set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

create trigger assist_requests_touch
  before update on public.assist_requests
  for each row execute function private.touch_updated_at();

-------------------------------------------------------------------------------
-- 2. Row Level Security: members read their company's rows; nobody else sees anything.
-------------------------------------------------------------------------------
alter table public.ops_links       enable row level security;
alter table public.assist_requests enable row level security;
alter table public.decisions       enable row level security;
alter table public.webhook_events  enable row level security;

revoke all on public.ops_links, public.assist_requests, public.decisions, public.webhook_events
  from anon, authenticated;

grant select on public.ops_links, public.assist_requests, public.decisions to authenticated;
grant all on public.ops_links, public.assist_requests, public.decisions, public.webhook_events
  to service_role;

create policy ops_links_select on public.ops_links
  for select to authenticated
  using (private.is_member(company_id));

create policy assist_requests_select on public.assist_requests
  for select to authenticated
  using (private.is_member(company_id));

create policy decisions_select on public.decisions
  for select to authenticated
  using (private.is_member(company_id));

-- webhook_events: no policy and no grant for users.

-------------------------------------------------------------------------------
-- 3. Realtime: the approval page updates live. Realtime applies the select policy above.
-------------------------------------------------------------------------------
alter publication supabase_realtime add table public.assist_requests;
