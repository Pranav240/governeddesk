// Upgrade extras: tenant isolation and wiring checks for Redis, MongoDB and Razorpay on the DEPLOYED API.
//   node --env-file=.env.test scripts/cloud-upgrade-check.mjs <api-url> [--out results/cloud_extras.json]
// $0: no model call. Every ask here is refused before the model (the live lifetime cap is reached,
// and the rate limit runs before the cap). Creates throwaway users A and B (admins of companies A and
// B), deletes them and their companies at the end; one Razorpay TEST order is created and left in
// Razorpay's test dashboard (no money).
// Not covered live: the retrieval cache (it only runs after the cap check, which refuses every ask).
import { createClient } from '@supabase/supabase-js';
import { randomUUID } from 'node:crypto';
import { writeFileSync } from 'node:fs';

const API = (process.argv[2] || '').replace(/\/$/, '');
const outIdx = process.argv.indexOf('--out');
const OUT = outIdx > 0 ? process.argv[outIdx + 1] : 'results/cloud_extras.json';
const { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY: PUB, SUPABASE_SECRET_KEY: SECRET } = process.env;
if (!API.startsWith('https://') || !SUPABASE_URL || !PUB || !SECRET) {
  console.error('Usage: node --env-file=.env.test scripts/cloud-upgrade-check.mjs https://<api-url>');
  process.exit(2);
}
const opts = { auth: { persistSession: false, autoRefreshToken: false } };
const admin = createClient(SUPABASE_URL, SECRET, opts);
const run = Date.now();
const created = { users: [], companies: [] };
const checks = [];
const check = (name, ok, detail = '') => {
  checks.push({ name, pass: !!ok, detail: String(detail).slice(0, 300) });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${ok ? '' : `  ${detail}`}`);
};

async function call(user, method, path, body) {
  const res = await fetch(`${API}${path}`, {
    method,
    headers: { Authorization: `Bearer ${user.token}`, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  });
  return { status: res.status, json: await res.json().catch(() => null), retryAfter: res.headers.get('retry-after') };
}

async function makeUser(tag) {
  const email = `cloud-${tag}-${run}@example.com`;
  const password = randomUUID();
  const { data, error } = await admin.auth.admin.createUser({ email, password, email_confirm: true });
  if (error) throw new Error(`createUser ${tag}: ${error.message}`);
  created.users.push(data.user.id);
  const client = createClient(SUPABASE_URL, PUB, opts);
  const s = await client.auth.signInWithPassword({ email, password });
  if (s.error) throw new Error(`signIn ${tag}: ${s.error.message}`);
  const co = await client.rpc('create_company', { company_name: `Cloud extras ${tag} ${run}` });
  if (co.error) throw new Error(`create_company ${tag}: ${co.error.message}`);
  created.companies.push(co.data);
  return { id: data.user.id, token: s.data.session.access_token, company: co.data };
}

try {
  const a = await makeUser('a');
  const b = await makeUser('b');

  // MongoDB transcripts (opt-in per company).
  let r = await call(a, 'GET', `/transcripts?company_id=${a.company}`);
  check('01 A reads own transcripts: MongoDB configured, off by default',
    r.status === 200 && r.json?.configured === true && r.json?.enabled === false, `${r.status} ${JSON.stringify(r.json)}`);
  r = await call(b, 'GET', `/transcripts?company_id=${a.company}`);
  check('02 B cannot read company A transcripts (404)', r.status === 404, r.status);
  r = await call(b, 'POST', '/transcripts/settings', { company_id: a.company, enabled: true });
  const aAfterB = await call(a, 'GET', `/transcripts?company_id=${a.company}`);
  check('03 B cannot switch company A transcripts on (404, still off)',
    r.status === 404 && aAfterB.json?.enabled === false, `${r.status} enabled=${aAfterB.json?.enabled}`);
  r = await call(a, 'POST', '/transcripts/settings', { company_id: a.company, enabled: true });
  const bOwn = await call(b, 'GET', `/transcripts?company_id=${b.company}`);
  check('04 A switches A on; company B stays off', r.status === 200 && r.json?.enabled === true && bOwn.json?.enabled === false,
    `${r.status} ${JSON.stringify(r.json)} B=${bOwn.json?.enabled}`);
  r = await call(b, 'POST', '/transcripts/clear', { company_id: a.company });
  check('05 B cannot clear company A transcripts (404)', r.status === 404, r.status);
  r = await call(a, 'POST', '/transcripts/settings', { company_id: a.company, enabled: false });
  check('06 A switches A off again', r.status === 200 && r.json?.enabled === false, `${r.status} ${JSON.stringify(r.json)}`);

  // Razorpay test mode.
  r = await call(a, 'POST', '/billing/checkout', { company_id: a.company });
  check('07 A creates a Razorpay TEST order for company A',
    r.status === 200 && String(r.json?.order_id).startsWith('order_') && String(r.json?.key_id).startsWith('rzp_test_'),
    `${r.status} ${JSON.stringify(r.json)}`);
  r = await call(b, 'POST', '/billing/checkout', { company_id: a.company });
  check('08 B cannot start a checkout for company A (404)', r.status === 404, r.status);
  const wh = await fetch(`${API}/billing/webhook`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
  check('09 unsigned webhook refused (400; was 503 before the secret was set)', wh.status === 400, wh.status);

  // Redis rate limit (10 per user per company per 60 s), before the cap check.
  const statuses = [];
  for (let i = 0; i < 11; i++) {
    const x = await call(b, 'POST', '/ask', { company_id: b.company, question: `Rate test ${i} ${run}?` });
    statuses.push({ status: x.status, retryAfter: x.retryAfter, detail: x.json?.detail });
  }
  const first10 = statuses.slice(0, 10);
  const eleventh = statuses[10];
  check('10 B: asks 1-10 pass the rate limit (refused later by the lifetime cap, no Retry-After)',
    first10.every((s) => s.retryAfter === null && s.status === 429 && /budget|cap|limit/i.test(String(s.detail))), JSON.stringify(first10));
  check('11 B: ask 11 within 60 s is rate-limited (429 + Retry-After)',
    eleventh.status === 429 && Number(eleventh.retryAfter) > 0, JSON.stringify(eleventh));
  r = await call(a, 'POST', '/ask', { company_id: a.company, question: `Rate test A ${run}?` });
  check('12 A is not slowed by B\'s limit (no Retry-After)', r.retryAfter === null, `${r.status} ${r.retryAfter}`);

  const usage = await admin.from('model_usage').select('id').in('user_id', [a.id, b.id]);
  check('13 no model usage recorded for A or B ($0)', (usage.data ?? []).length === 0, JSON.stringify(usage.data ?? usage.error));
} catch (err) {
  check('setup', false, err.message);
} finally {
  if (created.companies.length) await admin.from('companies').delete().in('id', created.companies);
  for (const id of created.users) await admin.auth.admin.deleteUser(id);
}

const passed = checks.filter((c) => c.pass).length;
const result = { what: 'Upgrade extras: Redis, MongoDB and Razorpay wired into the deployed API', date_utc: new Date().toISOString(),
  api: API, passed, failed: checks.length - passed, checks };
writeFileSync(OUT, `${JSON.stringify(result, null, 2)}\n`);
console.log(`\n${passed} passed, ${checks.length - passed} failed -> ${OUT}`);
process.exit(checks.length - passed ? 1 : 0);
