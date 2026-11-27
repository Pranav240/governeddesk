// GovernedDesk: Row Level Security test against your real Supabase project.
// Run from the repo root:  npm run test:rls
// Creates 3 throwaway users and 2 companies, checks isolation, then deletes everything.

import { createClient } from '@supabase/supabase-js';
import { randomUUID } from 'node:crypto';

const SUPABASE_URL = process.env.SUPABASE_URL;
const PUB = process.env.SUPABASE_PUBLISHABLE_KEY;
const SECRET = process.env.SUPABASE_SECRET_KEY; // setup and cleanup only
if (!SUPABASE_URL || !PUB || !SECRET) {
  console.error('Missing env vars. Copy .env.test.example to .env.test and fill it in.');
  process.exit(2);
}

const opts = { auth: { persistSession: false, autoRefreshToken: false } };
const admin = createClient(SUPABASE_URL, SECRET, opts);
const BUCKET = 'policy-docs';
const run = Date.now();
const created = { users: [], companies: [], files: [] };
let passed = 0;
let failed = 0;

function check(name, ok, detail = '') {
  if (ok) { passed++; console.log(`PASS  ${name}`); }
  else { failed++; console.log(`FAIL  ${name}  ${detail}`); }
}

const none = (res) => !res.error && (res.data?.length ?? 0) === 0; // allowed query, zero rows
const txt = (s) => new Blob([s], { type: 'text/plain' });

async function makeUser(tag) {
  const email = `rls-${tag}-${run}@example.com`;
  const password = randomUUID();
  const { data, error } = await admin.auth.admin.createUser({ email, password, email_confirm: true });
  if (error) throw new Error(`createUser ${tag}: ${error.message}`);
  created.users.push(data.user.id);
  const client = createClient(SUPABASE_URL, PUB, opts);
  const { error: e2 } = await client.auth.signInWithPassword({ email, password });
  if (e2) throw new Error(`signIn ${tag}: ${e2.message}`);
  return { id: data.user.id, client };
}

try {
  // ---- setup ----
  const a = await makeUser('a'); // admin of company A
  const b = await makeUser('b'); // admin of company B
  const c = await makeUser('c'); // agent in company A

  const ra = await a.client.rpc('create_company', { company_name: `Acme ${run}` });
  if (ra.error) throw new Error(`create_company A: ${ra.error.message}`);
  const coA = ra.data; created.companies.push(coA);

  const rb = await b.client.rpc('create_company', { company_name: `Beta ${run}` });
  if (rb.error) throw new Error(`create_company B: ${rb.error.message}`);
  const coB = rb.data; created.companies.push(coB);

  const rc = await admin.from('memberships').insert({ company_id: coA, user_id: c.id, role: 'agent' });
  if (rc.error) throw new Error(`add C as agent: ${rc.error.message}`);

  // ---- own-company actions that must work ----
  const pathA = `${coA}/refund-policy.txt`;
  const up = await a.client.storage.from(BUCKET).upload(pathA, txt('Refunds within 30 days.'));
  check('01 A can upload to own company folder', !up.error, up.error?.message);
  if (!up.error) created.files.push(pathA);

  const ins = await a.client.from('documents')
    .insert({ company_id: coA, title: 'Refund policy', storage_path: pathA })
    .select().single();
  check('02 A can register a document in own company', !ins.error, ins.error?.message);
  const docA = ins.data;

  const r3 = await a.client.from('companies').select('id');
  check('03 A sees exactly one company, its own',
    r3.data?.length === 1 && r3.data[0].id === coA, JSON.stringify(r3.data ?? r3.error));

  // ---- cross-company reads must return nothing ----
  check('04 B cannot see company A', none(await b.client.from('companies').select('id').eq('id', coA)));
  check('05 B cannot read A documents', none(await b.client.from('documents').select('id').eq('company_id', coA)));
  check('06 B cannot see A members', none(await b.client.from('memberships').select('user_id').eq('company_id', coA)));
  check('07 B cannot download A file', !!(await b.client.storage.from(BUCKET).download(pathA)).error);
  const r8 = await b.client.storage.from(BUCKET).list(coA);
  check('08 B cannot list A folder', (r8.data?.length ?? 0) === 0);

  // ---- cross-company writes must fail ----
  check('09 B cannot insert a document into company A',
    !!(await b.client.from('documents').insert({ company_id: coA, title: 'x', storage_path: `${coA}/x.txt` })).error);

  const pB = `${coA}/from-b.txt`;
  const r10 = await b.client.storage.from(BUCKET).upload(pB, txt('x'));
  if (!r10.error) created.files.push(pB);
  check('10 B cannot upload into A folder', !!r10.error);

  check('11 B cannot add itself to company A',
    !!(await b.client.from('memberships').insert({ company_id: coA, user_id: b.id, role: 'admin' })).error);

  check('12 A cannot point a document at a file in company B',
    !!(await a.client.from('documents').insert({ company_id: coA, title: 'bad', storage_path: `${coB}/x.txt` })).error);

  // ---- paths that must go through the RPC or the backend ----
  check('13 Direct insert into companies is blocked',
    !!(await b.client.from('companies').insert({ name: 'Sneaky' })).error);
  if (docA) {
    check('14 Users cannot write chunks directly',
      !!(await a.client.from('document_chunks')
        .insert({ company_id: coA, document_id: docA.id, chunk_index: 0, content: 'x' })).error);
  }

  // ---- roles inside one company ----
  const r15 = await c.client.from('documents').select('id').eq('company_id', coA);
  check('15 Agent C can read company A documents', r15.data?.length === 1, JSON.stringify(r15.data ?? r15.error));
  if (docA) {
    const del = await c.client.from('documents').delete().eq('id', docA.id).select();
    check('16 Agent C cannot delete documents', (del.data?.length ?? 0) === 0);
    const still = await a.client.from('documents').select('id').eq('id', docA.id);
    check('17 Document still exists after agent delete attempt', still.data?.length === 1);
  }

  // ---- signed out ----
  const anon = createClient(SUPABASE_URL, PUB, opts);
  const r18 = await anon.from('documents').select('id');
  check('18 Signed-out user reads no documents', (r18.data?.length ?? 0) === 0);
  check('19 Signed-out user cannot create a company',
    !!(await anon.rpc('create_company', { company_name: 'anon co' })).error);
} catch (err) {
  failed++;
  console.error('SETUP ERROR:', err.message);
} finally {
  if (created.files.length) await admin.storage.from(BUCKET).remove(created.files);
  if (created.companies.length) await admin.from('companies').delete().in('id', created.companies);
  for (const id of created.users) await admin.auth.admin.deleteUser(id);
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
}
