-- GovernedDesk week 2: vector search over a company's chunks.
-- security invoker: runs as the calling user, so RLS on document_chunks decides what is searchable.
-- The secret key is never needed to answer a question.

create or replace function public.match_chunks(
  query_embedding extensions.vector(384),
  target_company  uuid,
  match_count     int default 5
)
returns table (
  id          bigint,
  document_id uuid,
  chunk_index int,
  content     text,
  metadata    jsonb,
  similarity  double precision
)
language sql stable security invoker set search_path = ''
as $$
  select c.id,
         c.document_id,
         c.chunk_index,
         c.content,
         c.metadata,
         1 - (c.embedding operator(extensions.<=>) query_embedding) as similarity
  from public.document_chunks c
  where c.company_id = target_company
    and c.embedding is not null
  order by c.embedding operator(extensions.<=>) query_embedding
  limit least(greatest(match_count, 1), 20);
$$;

revoke all on function public.match_chunks(extensions.vector, uuid, int) from public, anon;
grant execute on function public.match_chunks(extensions.vector, uuid, int) to authenticated, service_role;
