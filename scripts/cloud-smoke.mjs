// GovernedDesk week 8: end-to-end smoke test against a deployed API (Cloud Run).
// Run from the repo root:  npm run test:cloud -- https://<service-url>
// Creates 2 throwaway users and companies, uploads one policy, ingests it through the API,
// asks one answerable and one off-topic question, checks tenant isolation and the usage cap
// table, then deletes everything (usage rows stay: they count spend). About $0.003 of model use.
import { createClient } from '@supabase/supabase-js';
import { randomUUID } from 'node:crypto';

const API = (process.argv[2] || process.env.API_URL || '').replace(/\/$/, '');
const { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY: PUB, SUPABASE_SECRET_KEY: SECRET } = process.env;
if (!API || !SUPABASE_URL || !PUB || !SECRET) {
  console.error('Usage: npm run test:cloud -- https://<service-url>   (needs .env.test)');
  process.exit(2);
}
const opts = { auth: { persistSession: false, autoRefreshToken: false } };
const admin = createClient(SUPABASE_URL, SECRET, opts);
const run = Date.now();
const created = { users: [], companies: [], files: [] };
let passed = 0;
let failed = 0;
const check = (name, ok, detail = '') => {
  if (ok) { passed++; console.log(`PASS  ${name}`); } else { failed++; console.log(`FAIL  ${name}  ${detail}`); }
};

async function makeUser(tag) {
  const email = `cloud-${tag}-${run}@example.com`;
  const password = randomUUID();
  const { data, error } = await admin.auth.admin.createUser({ email, password, email_confirm: true });
  if (error) throw new Error(`createUser ${tag}: ${error.message}`);
  created.users.push(data.user.id);
  const client = createClient(SUPABASE_URL, PUB, opts);
  const s = await client.auth.signInWithPassword({ email, password });
  if (s.error) throw new Error(`signIn ${tag}: ${s.error.message}`);
  return { id: data.user.id, client, token: s.data.session.access_token };
}

async function post(path, token, body) {
  const t = performance.now();
  const res = await fetch(`${API}${path}`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  return { status: res.status, json: await res.json().catch(() => null), ms: Math.round(performance.now() - t) };
}

const POLICY = `Brightcart refund policy.
Customers can return unused items within 30 days of delivery for a full refund to the original payment method.
Refunds are issued within 5 business days after the returned item is received.
Gift cards and opened software cannot be returned.`;

try {
  const h = await fetch(`${API}/health`);
  check('01 /health answers 200', h.status === 200);

  const a = await makeUser('a');
  const b = await makeUser('b');
  const ra = await a.client.rpc('create_company', { company_name: `Cloud A ${run}` });
  if (ra.error) throw new Error(`create_company A: ${ra.error.message}`);
  const coA = ra.data; created.companies.push(coA);
  const rb = await b.client.rpc('create_company', { company_name: `Cloud B ${run}` });
  if (rb.error) throw new Error(`create_company B: ${rb.error.message}`);
  created.companies.push(rb.data);

  const path = `${coA}/${randomUUID()}-refund-policy.txt`;
  const up = await a.client.storage.from('policy-docs').upload(path, new Blob([POLICY], { type: 'text/plain' }));
  if (up.error) throw new Error(`upload: ${up.error.message}`);
  created.files.push(path);
  const doc = await a.client.from('documents')
    .insert({ company_id: coA, title: 'Refund policy', storage_path: path }).select().single();
  if (doc.error) throw new Error(`document: ${doc.error.message}`);

  const ing = await post(`/ingest/${doc.data.id}`, a.token);
  check('02 ingest through the cloud API', ing.status === 200, JSON.stringify(ing.json));
  console.log(`      ingest ${ing.ms} ms`);

  const ok = await post('/ask', a.token, { company_id: coA, question: 'How long do I have to return an item?' });
  check('03 answerable question gets a cited answer',
    ok.status === 200 && ok.json?.refused === false && ok.json?.citations?.length > 0, JSON.stringify(ok.json));
  console.log(`      ask ${ok.ms} ms, model ${ok.json?.usage?.model}, $${ok.json?.usage?.cost_usd}`);

  const off = await post('/ask', a.token, { company_id: coA, question: 'What is the capital of France?' });
  check('04 off-topic question is refused', off.status === 200 && off.json?.refused === true, JSON.stringify(off.json));
  console.log(`      refusal ${off.ms} ms, reason ${off.json?.reason}`);

  const cross = await post('/ask', b.token, { company_id: coA, question: 'How long do I have to return an item?' });
  check('05 user B cannot ask about company A (404, no model call)', cross.status === 404, `${cross.status}`);
  const crossIng = await post(`/ingest/${doc.data.id}`, b.token);
  check('06 user B cannot ingest company A documents', crossIng.status === 404, `${crossIng.status}`);

  const used = await admin.from('model_usage').select('route, cost_usd').eq('user_id', a.id);
  check('07 usage rows recorded with cost (2 asks)',
    used.data?.length === 2 && used.data.some((r) => Number(r.cost_usd) > 0), JSON.stringify(used.data ?? used.error));
} catch (err) {
  failed++;
  console.error('SETUP ERROR:', err.message);
} finally {
  if (created.files.length) await admin.storage.from('policy-docs').remove(created.files);
  if (created.companies.length) await admin.from('companies').delete().in('id', created.companies);
  for (const id of created.users) await admin.auth.admin.deleteUser(id);
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
}
