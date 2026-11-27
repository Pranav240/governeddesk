-- GovernedDesk, week 1 foundation
-- Tenants (companies), members, documents, chunks, file storage, Row Level Security.
-- Embedding size 384 = BAAI/bge-small-en-v1.5 (free, runs on CPU).
-- If you pick another embedding model, change vector(384) BEFORE the first push.

-------------------------------------------------------------------------------
-- 0. Extensions and a private schema (the API does not expose "private")
-------------------------------------------------------------------------------
create extension if not exists vector with schema extensions;

create schema if not exists private;
revoke all on schema private from public;
grant usage on schema private to authenticated;

-------------------------------------------------------------------------------
-- 1. Tables
-------------------------------------------------------------------------------
create type public.member_role as enum ('admin', 'agent', 'approver');

create table public.companies (
  id          uuid primary key default gen_random_uuid(),
  name        text not null check (char_length(name) between 2 and 80),
  created_at  timestamptz not null default now()
);

create table public.memberships (
  company_id  uuid not null references public.companies(id) on delete cascade,
  user_id     uuid not null references auth.users(id) on delete cascade,
  role        public.member_role not null default 'agent',
  created_at  timestamptz not null default now(),
  primary key (company_id, user_id)
);
create index memberships_user_idx on public.memberships (user_id);

create table public.documents (
  id            uuid primary key default gen_random_uuid(),
  company_id    uuid not null references public.companies(id) on delete cascade,
  title         text not null check (char_length(title) between 1 and 200),
  storage_path  text not null unique,
  status        text not null default 'uploaded'
                check (status in ('uploaded', 'processing', 'ready', 'failed')),
  uploaded_by   uuid default auth.uid() references auth.users(id) on delete set null,
  created_at    timestamptz not null default now(),
  unique (id, company_id),
  -- a document row can only point at a file inside its own company's folder
  constraint storage_path_in_company_folder
    check (storage_path like company_id::text || '/%')
);
create index documents_company_idx on public.documents (company_id);

create table public.document_chunks (
  id           bigint generated always as identity primary key,
  company_id   uuid not null,
  document_id  uuid not null,
  chunk_index  int  not null check (chunk_index >= 0),
  content      text not null,
  metadata     jsonb not null default '{}'::jsonb,
  embedding    extensions.vector(384),
  unique (document_id, chunk_index),
  -- a chunk's company must match its document's company
  foreign key (document_id, company_id)
    references public.documents (id, company_id) on delete cascade
);
create index document_chunks_company_idx on public.document_chunks (company_id);
create index document_chunks_embedding_idx
  on public.document_chunks using hnsw (embedding extensions.vector_cosine_ops);

-------------------------------------------------------------------------------
-- 2. Helper functions (security definer, so policies don't loop on memberships)
-------------------------------------------------------------------------------
create or replace function private.is_member(cid uuid)
returns boolean
language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from public.memberships m
    where m.company_id = cid
      and m.user_id = (select auth.uid())
  );
$$;

create or replace function private.has_role(cid uuid, allowed public.member_role[])
returns boolean
language sql stable security definer set search_path = ''
as $$
  select exists (
    select 1 from public.memberships m
    where m.company_id = cid
      and m.user_id = (select auth.uid())
      and m.role = any (allowed)
  );
$$;

-- First folder of a storage path as a company id; null if it is not a uuid.
create or replace function private.path_company(object_name text)
returns uuid
language sql stable set search_path = ''
as $$
  select case
    when split_part(object_name, '/', 1)
         ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
    then split_part(object_name, '/', 1)::uuid
  end;
$$;

revoke all on function private.is_member(uuid) from public;
revoke all on function private.has_role(uuid, public.member_role[]) from public;
revoke all on function private.path_company(text) from public;
grant execute on function private.is_member(uuid) to authenticated;
grant execute on function private.has_role(uuid, public.member_role[]) to authenticated;
grant execute on function private.path_company(text) to authenticated;

-- The only way to create a company: makes it and adds the caller as admin, in one step.
-- Each user may be admin of at most 3 companies (stops spam sign-ups filling the free tier).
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

revoke all on function public.create_company(text) from public, anon;
grant execute on function public.create_company(text) to authenticated;

-------------------------------------------------------------------------------
-- 3. Row Level Security
--    No policy = denied. The secret key bypasses all of this, so it is only
--    for backend jobs (ingestion writes chunks). Never use it on the read path.
-------------------------------------------------------------------------------
alter table public.companies       enable row level security;
alter table public.memberships     enable row level security;
alter table public.documents       enable row level security;
alter table public.document_chunks enable row level security;

-- Explicit grants: do not rely on platform default privileges.
-- Grants decide which commands a role may run at all; RLS policies then decide which rows.
revoke all on public.companies, public.memberships,
              public.documents, public.document_chunks from anon, authenticated;

grant select, update                 on public.companies       to authenticated;
grant select                         on public.memberships     to authenticated;
grant select, insert, update, delete on public.documents       to authenticated;
grant select                         on public.document_chunks to authenticated;

-- Backend jobs and test setup/cleanup (secret key). Bypasses RLS but still needs grants.
grant all on public.companies, public.memberships,
             public.documents, public.document_chunks to service_role;

-- companies: members read; admins rename. Create only via create_company().
create policy companies_select on public.companies
  for select to authenticated
  using (private.is_member(id));

create policy companies_update on public.companies
  for update to authenticated
  using (private.has_role(id, array['admin']::public.member_role[]))
  with check (private.has_role(id, array['admin']::public.member_role[]));

-- memberships: members see who is in their company. Adding people comes later.
create policy memberships_select on public.memberships
  for select to authenticated
  using (private.is_member(company_id));

-- documents: members read; admins and agents add; admins edit and delete.
create policy documents_select on public.documents
  for select to authenticated
  using (private.is_member(company_id));

create policy documents_insert on public.documents
  for insert to authenticated
  with check (
    private.has_role(company_id, array['admin', 'agent']::public.member_role[])
    and uploaded_by = (select auth.uid())
  );

create policy documents_update on public.documents
  for update to authenticated
  using (private.has_role(company_id, array['admin']::public.member_role[]))
  with check (private.has_role(company_id, array['admin']::public.member_role[]));

create policy documents_delete on public.documents
  for delete to authenticated
  using (private.has_role(company_id, array['admin']::public.member_role[]));

-- document_chunks: members read. Writes only by the backend (secret key).
create policy document_chunks_select on public.document_chunks
  for select to authenticated
  using (private.is_member(company_id));

-------------------------------------------------------------------------------
-- 4. Storage: private bucket, one folder per company: <company_id>/<file>
-------------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'policy-docs', 'policy-docs', false, 10485760,  -- 10 MB
  array[
    'application/pdf',
    'text/plain',
    'text/markdown',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
  ]
)
on conflict (id) do nothing;

create policy policy_docs_select on storage.objects
  for select to authenticated
  using (bucket_id = 'policy-docs'
         and private.is_member(private.path_company(name)));

create policy policy_docs_insert on storage.objects
  for insert to authenticated
  with check (bucket_id = 'policy-docs'
              and private.has_role(private.path_company(name),
                                   array['admin', 'agent']::public.member_role[]));

create policy policy_docs_update on storage.objects
  for update to authenticated
  using (bucket_id = 'policy-docs'
         and private.has_role(private.path_company(name), array['admin']::public.member_role[]))
  with check (bucket_id = 'policy-docs'
              and private.has_role(private.path_company(name), array['admin']::public.member_role[]));

create policy policy_docs_delete on storage.objects
  for delete to authenticated
  using (bucket_id = 'policy-docs'
         and private.has_role(private.path_company(name), array['admin']::public.member_role[]));
