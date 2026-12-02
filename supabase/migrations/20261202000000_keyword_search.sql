-- Week 4: keyword (full-text) search next to vector search, so the API can fuse the two (hybrid).
-- Like match_chunks, keyword_chunks is security invoker: RLS limits it to the caller's companies.

alter table public.document_chunks
  add column fts tsvector generated always as (
    to_tsvector('english'::regconfig, coalesce(metadata ->> 'title', '') || ' ' || content)
  ) stored;

create index document_chunks_fts_idx on public.document_chunks using gin (fts);

-- query_text uses websearch syntax; the API joins the question's words with "or", so a chunk
-- matches if it shares any non-stopword. Codes like E-417 become phrases ('e' <-> '-417').
-- Also returns cosine similarity, so gate 1 can judge keyword-found chunks the same way.
create or replace function public.keyword_chunks(
  query_text      text,
  query_embedding extensions.vector(384),
  target_company  uuid,
  match_count     int default 20
)
returns table (
  id            bigint,
  document_id   uuid,
  chunk_index   int,
  content       text,
  metadata      jsonb,
  similarity    double precision,
  keyword_score real
)
language sql stable security invoker set search_path = ''
as $$
  select c.id,
         c.document_id,
         c.chunk_index,
         c.content,
         c.metadata,
         1 - (c.embedding operator(extensions.<=>) query_embedding) as similarity,
         ts_rank_cd(c.fts, q) as keyword_score
  from public.document_chunks c,
       websearch_to_tsquery('english'::regconfig, left(query_text, 2000)) q
  where c.company_id = target_company
    and c.embedding is not null
    and c.fts @@ q
  order by keyword_score desc, c.id
  limit least(greatest(match_count, 1), 20);
$$;

revoke all on function public.keyword_chunks(text, extensions.vector, uuid, int) from public, anon;
grant execute on function public.keyword_chunks(text, extensions.vector, uuid, int) to authenticated, service_role;
