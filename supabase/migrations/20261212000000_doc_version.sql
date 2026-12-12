-- Upgrade phase 3: a per-company document version for the API's retrieval cache (Redis).
-- The cache key carries it: gd:ret:{company_id}:{doc_version}:... Any change to a company's documents
-- bumps it, so cached search results from before the change are never read again (they expire by TTL).
-- Users cannot set it: authenticated may update only companies.name (migration 20261207000000).

alter table public.companies add column doc_version bigint not null default 0;

create or replace function public.bump_doc_version()
returns trigger
language plpgsql security definer set search_path = ''
as $$
begin
  update public.companies
     set doc_version = doc_version + 1
   where id = coalesce(new.company_id, old.company_id);
  return null;
end;
$$;

revoke all on function public.bump_doc_version() from public, anon, authenticated;

-- Upload (insert), delete, and every status change (ingest sets processing, then ready or failed
-- after its chunks are written). A re-ingest therefore bumps it too.
create trigger documents_bump_doc_version
  after insert or delete or update of status, company_id on public.documents
  for each row execute function public.bump_doc_version();
