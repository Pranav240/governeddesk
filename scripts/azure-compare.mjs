// Upgrade phase 7: the same API image on Azure Container Apps vs Cloud Run, on model-free routes only.
// Run from the repo root, after both services have been idle (no requests) for 20+ minutes:
//   node --env-file=.env.test scripts/azure-compare.mjs --azure <url> --cloudrun <url> --out results/phase7_azure.json [--n 30]
// One run = one cold sample per platform, then n warm samples of /health and /search each.
// Each run is appended to the --out file, so 3 runs give 3 cold samples.
//
// Order matters: the cold /health requests go first, before anything else touches either service.
// Then a throwaway company gets one policy, ingested through Cloud Run (the Azure copy has no
// Supabase secret key: it can only search as the user, under RLS, and has no model key at all).
// Then: first /search on each (loads the embedding model), n warm rounds interleaved
// (Azure, Cloud Run, Azure, ...), and 2 isolation checks: user B searching company A gets 0 chunks
// on both. Everything created is deleted at the end.
import { createClient } from '@supabase/supabase-js';
import { randomUUID } from 'node:crypto';
import { readFileSync, writeFileSync, existsSync } from 'node:fs';

const arg = (name, dflt) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : dflt;
};
const AZURE = (arg('azure', '') || '').replace(/\/$/, '');
const CLOUDRUN = (arg('cloudrun', '') || '').replace(/\/$/, '');
const OUT = arg('out', 'results/phase7_azure.json');
const N = Number(arg('n', '30'));
const { SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY: PUB, SUPABASE_SECRET_KEY: SECRET } = process.env;
if (!AZURE || !CLOUDRUN || !SUPABASE_URL || !PUB || !SECRET) {
  console.error('Usage: node --env-file=.env.test scripts/azure-compare.mjs --azure <url> --cloudrun <url> [--out file] [--n 30]');
  process.exit(2);
}
const PLATFORMS = { azure: AZURE, cloudrun: CLOUDRUN };
const opts = { auth: { persistSession: false, autoRefreshToken: false } };
const admin = createClient(SUPABASE_URL, SECRET, opts);
const run = Date.now();
const created = { users: [], companies: [], files: [] };
const checks = [];
const check = (name, ok, detail = '') => {
  checks.push({ name, pass: !!ok, ...(ok ? {} : { detail }) });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${ok ? '' : `  ${detail}`}`);
};

async function timed(url, init) {
  const t = performance.now();
  const res = await fetch(url, init);
  const json = await res.json().catch(() => null);
  return { status: res.status, json, ms: Math.round(performance.now() - t) };
}
const health = (base) => timed(`${base}/health`);
const search = (base, token, companyId) => timed(`${base}/search`, {
  method: 'POST',
  headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
  body: JSON.stringify({ company_id: companyId, query: 'How long do I have to return an item?', k: 5 }),
});

// Nearest-rank percentile on a sorted copy.
const pct = (xs, p) => {
  const s = [...xs].sort((a, b) => a - b);
  return s[Math.max(0, Math.ceil((p / 100) * s.length) - 1)];
};
const summary = (xs) => ({ n: xs.length, p50: pct(xs, 50), p95: pct(xs, 95), min: Math.min(...xs), max: Math.max(...xs) });

async function makeUser(tag) {
  const email = `azcmp-${tag}-${run}@example.com`;
  const password = randomUUID();
  const { data, error } = await admin.auth.admin.createUser({ email, password, email_confirm: true });
  if (error) throw new Error(`createUser ${tag}: ${error.message}`);
  created.users.push(data.user.id);
  const client = createClient(SUPABASE_URL, PUB, opts);
  const s = await client.auth.signInWithPassword({ email, password });
  if (s.error) throw new Error(`signIn ${tag}: ${s.error.message}`);
  return { client, token: s.data.session.access_token };
}

const POLICY = `Brightcart refund policy.
Customers can return unused items within 30 days of delivery for a full refund to the original payment method.
Refunds are issued within 5 business days after the returned item is received.
Gift cards and opened software cannot be returned.`;

const result = { started_at: new Date(run).toISOString(), n_warm: N, cold: {}, first_search: {}, warm: {}, checks };
try {
  // 1. Cold: the first request each service sees in this run.
  for (const [name, base] of Object.entries(PLATFORMS)) {
    const r = await health(base);
    result.cold[name] = { health_ms: r.ms, status: r.status };
    console.log(`cold /health ${name}: ${r.ms} ms (${r.status})`);
  }
  check('01 cold /health 200 on both', result.cold.azure.status === 200 && result.cold.cloudrun.status === 200,
    JSON.stringify(result.cold));

  // 2. Setup: two throwaway users and companies; one policy for company A, ingested via Cloud Run.
  const a = await makeUser('a');
  const b = await makeUser('b');
  const ra = await a.client.rpc('create_company', { company_name: `AzCmp A ${run}` });
  if (ra.error) throw new Error(`create_company A: ${ra.error.message}`);
  const coA = ra.data; created.companies.push(coA);
  const rb = await b.client.rpc('create_company', { company_name: `AzCmp B ${run}` });
  if (rb.error) throw new Error(`create_company B: ${rb.error.message}`);
  created.companies.push(rb.data);
  const path = `${coA}/${randomUUID()}-refund-policy.txt`;
  const up = await a.client.storage.from('policy-docs').upload(path, new Blob([POLICY], { type: 'text/plain' }));
  if (up.error) throw new Error(`upload: ${up.error.message}`);
  created.files.push(path);
  const doc = await a.client.from('documents')
    .insert({ company_id: coA, title: 'Refund policy', storage_path: path }).select().single();
  if (doc.error) throw new Error(`document: ${doc.error.message}`);
  const ing = await timed(`${CLOUDRUN}/ingest/${doc.data.id}`, { method: 'POST', headers: { Authorization: `Bearer ${a.token}` } });
  check('02 ingest through Cloud Run', ing.status === 200, JSON.stringify(ing.json));

  // 3. First /search on each instance (the embedding model loads on first use).
  for (const [name, base] of Object.entries(PLATFORMS)) {
    const r = await search(base, a.token, coA);
    result.first_search[name] = { ms: r.ms, status: r.status, chunks: r.json?.chunks?.length ?? null };
    console.log(`first /search ${name}: ${r.ms} ms, ${r.json?.chunks?.length} chunks`);
  }
  check('03 first /search finds the policy on both',
    ['azure', 'cloudrun'].every((p) => result.first_search[p].status === 200 && result.first_search[p].chunks > 0),
    JSON.stringify(result.first_search));

  // 4. Warm rounds, interleaved so both see the same network conditions.
  const lat = { azure: { health: [], search: [] }, cloudrun: { health: [], search: [] } };
  let bad = 0;
  for (let i = 0; i < N; i++) {
    for (const [name, base] of Object.entries(PLATFORMS)) {
      const h = await health(base);
      const s = await search(base, a.token, coA);
      if (h.status !== 200 || s.status !== 200 || !(s.json?.chunks?.length > 0)) bad++;
      lat[name].health.push(h.ms);
      lat[name].search.push(s.ms);
    }
  }
  check(`04 all ${N * 4} warm requests answered 200 (search with chunks)`, bad === 0, `${bad} bad`);
  for (const name of Object.keys(lat)) {
    result.warm[name] = { health: summary(lat[name].health), search: summary(lat[name].search) };
    console.log(`warm ${name}: /health p50 ${result.warm[name].health.p50} p95 ${result.warm[name].health.p95}; `
      + `/search p50 ${result.warm[name].search.p50} p95 ${result.warm[name].search.p95}`);
  }

  // 5. Isolation: user B searching company A gets nothing, on both platforms.
  for (const [name, base] of Object.entries(PLATFORMS)) {
    const r = await search(base, b.token, coA);
    const chunks = r.json?.chunks?.length ?? 0;
    check(`05 ${name}: user B searching company A gets 0 chunks`, chunks === 0, `${r.status} ${chunks} chunks`);
  }
} catch (err) {
  check('setup', false, err.message);
} finally {
  if (created.files.length) await admin.storage.from('policy-docs').remove(created.files);
  if (created.companies.length) await admin.from('companies').delete().in('id', created.companies);
  for (const id of created.users) await admin.auth.admin.deleteUser(id);
}

result.passed = checks.filter((c) => c.pass).length;
result.failed = checks.length - result.passed;
const file = existsSync(OUT) ? JSON.parse(readFileSync(OUT, 'utf8')) : { runs: [] };
file.runs.push(result);
writeFileSync(OUT, `${JSON.stringify(file, null, 2)}\n`);
console.log(`\n${result.passed} passed, ${result.failed} failed -> ${OUT} (run ${file.runs.length})`);
process.exit(result.failed ? 1 : 0);
