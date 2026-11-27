-- GovernedDesk: only allow policy-doc file names ending in .pdf, .txt, .md or .docx.
-- Why: the bucket's allowed_mime_types only checks the content type the client declares,
-- so "tool.exe" sent as application/pdf was accepted (scripts/storage-limits-test.mjs, check 04).
-- Limit: a harmful file renamed to .pdf still passes. Content scanning is out of scope for week 1.

drop policy if exists policy_docs_insert on storage.objects;
drop policy if exists policy_docs_update on storage.objects;

create policy policy_docs_insert on storage.objects
  for insert to authenticated
  with check (bucket_id = 'policy-docs'
              and lower(storage.extension(name)) in ('pdf', 'txt', 'md', 'docx')
              and private.has_role(private.path_company(name),
                                   array['admin', 'agent']::public.member_role[]));

create policy policy_docs_update on storage.objects
  for update to authenticated
  using (bucket_id = 'policy-docs'
         and private.has_role(private.path_company(name), array['admin']::public.member_role[]))
  with check (bucket_id = 'policy-docs'
              and lower(storage.extension(name)) in ('pdf', 'txt', 'md', 'docx')
              and private.has_role(private.path_company(name), array['admin']::public.member_role[]));
