// GovernedDesk week 8: pilot numbers straight from the database (counts only, no message text,
// no emails). Run from the repo root:  npm run pilot:report -- 2026-12-05
// The date is the pilot start (UTC); default: 7 days ago.
// Test users (throwaway accounts from the RLS, storage, smoke and eval scripts) are left out by their
// fixed name pattern, not by domain: pilot testers also sign up with @example.com addresses.
// Script usage rows also lose user_id when the scripts delete their users, so only rows with a user count.
import { createClient } from '@supabase/supabase-js';

const { SUPABASE_URL, SUPABASE_SECRET_KEY } = process.env;
if (!SUPABASE_URL || !SUPABASE_SECRET_KEY) {
  console.error('Needs .env.test (SUPABASE_URL, SUPABASE_SECRET_KEY).');
  process.exit(2);
}
const since = new Date(process.argv[2] || Date.now() - 7 * 864e5).toISOString();
const admin = createClient(SUPABASE_URL, SUPABASE_SECRET_KEY, { auth: { persistSession: false } });

async function all(table, columns, filter = (q) => q) {
  const rows = [];
  for (let from = 0; ; from += 1000) {
    const { data, error } = await filter(admin.from(table).select(columns)).range(from, from + 999);
    if (error) throw new Error(`${table}: ${error.message}`);
    rows.push(...data);
    if (data.length < 1000) return rows;
  }
}
// rls-test.mjs, storage-limits-test.mjs, cloud-smoke.mjs, api/eval/run_eval.py
const SCRIPT_USER = /^(rls|storage|cloud|eval)-[^@]*@example\.com$/i;
async function realUserIds() {
  const ids = new Set();
  for (let page = 1; ; page++) {
    const { data, error } = await admin.auth.admin.listUsers({ page, perPage: 1000 });
    if (error) throw new Error(`users: ${error.message}`);
    for (const u of data.users) if (!SCRIPT_USER.test(u.email || '')) ids.add(u.id);
    if (data.users.length < 1000) return ids;
  }
}
const pct = (xs, p) => {
  if (!xs.length) return null;
  const v = [...xs].sort((a, b) => a - b); const k = (v.length - 1) * p; const f = Math.floor(k);
  return Math.round(v[f] + (v[Math.min(f + 1, v.length - 1)] - v[f]) * (k - f));
};
const count = (xs, key) => xs.reduce((m, x) => ((m[key(x)] = (m[key(x)] || 0) + 1), m), {});

const real = await realUserIds();
const usage = (await all('model_usage', 'user_id, company_id, route, outcome, cost_usd, latency_ms, created_at',
  (q) => q.gte('created_at', since))).filter((r) => r.user_id && real.has(r.user_id));
const companies = new Set(usage.map((r) => r.company_id));
const docs = await all('documents', 'company_id, status', (q) => q.gte('created_at', since));
const requests = await all('assist_requests', 'company_id, status', (q) => q.gte('created_at', since));
const decisions = await all('decisions', 'company_id, decision', (q) => q.gte('created_at', since));
const inPilot = (r) => companies.has(r.company_id);

console.log(`Pilot since ${since.slice(0, 10)} (UTC). Real users only; counts, no content.\n`);
console.log(`Active users: ${new Set(usage.map((r) => r.user_id)).size}, companies: ${companies.size}`);
console.log(`Model calls: ${usage.length}, cost $${usage.reduce((s, r) => s + Number(r.cost_usd), 0).toFixed(4)}`);
console.log('Calls per day:', count(usage, (r) => r.created_at.slice(0, 10)));
for (const route of ['ask', 'assist']) {
  const rows = usage.filter((r) => r.route === route);
  if (!rows.length) continue;
  const ms = rows.map((r) => r.latency_ms).filter((x) => x != null);
  console.log(`\n/${route}: ${rows.length} calls, latency p50 ${pct(ms, 0.5) ?? "n/a"} ms, p95 ${pct(ms, 0.95) ?? "n/a"} ms (n=${ms.length})`);
  console.log('  outcomes:', count(rows, (r) => r.outcome ?? 'not recorded'));
}
console.log('\nDocuments uploaded (pilot companies):', count(docs.filter(inPilot), (r) => r.status));
console.log('Assist requests:', count(requests.filter(inPilot), (r) => r.status));
console.log('Approver decisions:', count(decisions.filter(inPilot), (r) => r.decision));
