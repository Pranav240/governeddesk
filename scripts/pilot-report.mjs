// GovernedDesk week 8: pilot numbers straight from the database (counts only, no message text,
// no emails). Run from the repo root:  npm run pilot:report -- 2026-12-05
// The date is the pilot start (UTC); default: 7 days ago.
// Test users (throwaway accounts from the RLS, storage, smoke and eval scripts) are left out by their
// fixed name pattern, not by domain: pilot testers also sign up with @example.com addresses.
// Script usage rows also lose user_id when the scripts delete their users, so only rows with a user count.
// Week 12: --exclude=a@x.com,b@y.com leaves out more accounts (the builder's own test accounts), and
// approver decisions are split by kind (an edit that keeps the arguments only rewrote the reply).
import { createClient } from '@supabase/supabase-js';

const { SUPABASE_URL, SUPABASE_SECRET_KEY } = process.env;
if (!SUPABASE_URL || !SUPABASE_SECRET_KEY) {
  console.error('Needs .env.test (SUPABASE_URL, SUPABASE_SECRET_KEY).');
  process.exit(2);
}
const dateArg = process.argv.slice(2).find((a) => !a.startsWith('--'));
const since = new Date(dateArg || Date.now() - 7 * 864e5).toISOString();
const exclude = new Set((process.argv.find((a) => a.startsWith('--exclude=')) || '--exclude=')
  .slice('--exclude='.length).split(',').map((e) => e.trim().toLowerCase()).filter(Boolean));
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
    for (const u of data.users) {
      const email = (u.email || '').toLowerCase();
      if (!SCRIPT_USER.test(email) && !exclude.has(email)) ids.add(u.id);
    }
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
const docs = (await all('documents', 'company_id, status, uploaded_by', (q) => q.gte('created_at', since)))
  .filter((r) => r.uploaded_by && real.has(r.uploaded_by)); // not the demo set (no uploader)
const requests = (await all('assist_requests', 'company_id, status, created_by', (q) => q.gte('created_at', since)))
  .filter((r) => r.created_by && real.has(r.created_by));
const decisions = (await all('decisions', 'company_id, decision, decided_by, sent, proposed_action, edited_args, edited_reply',
  (q) => q.gte('created_at', since))).filter((d) => d.decided_by && real.has(d.decided_by));
// Same keys and values, in any order.
const sameJson = (a, b) => JSON.stringify(sortKeys(a ?? {})) === JSON.stringify(sortKeys(b ?? {}));
function sortKeys(v) {
  if (Array.isArray(v)) return v.map(sortKeys);
  if (v && typeof v === 'object') return Object.fromEntries(Object.keys(v).sort().map((k) => [k, sortKeys(v[k])]));
  return v;
}
function decisionKind(d) {
  if (d.decision !== 'edit') return d.decision;
  const argsChanged = !sameJson(d.edited_args, d.proposed_action?.args);
  const replyChanged = (d.edited_reply || '').trim() !== (d.proposed_action?.reply || '').trim();
  if (argsChanged && replyChanged) return 'edit: details + reply';
  if (argsChanged) return 'edit: details only';
  return replyChanged ? 'edit: reply only' : 'edit: no change';
}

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
console.log('\nDocuments uploaded by real users:', count(docs, (r) => r.status));
console.log('Assist requests by real users:', count(requests, (r) => r.status));
console.log('Approver decisions (real users, any company):', count(decisions, decisionKind));
console.log('  deciders:', new Set(decisions.map((d) => d.decided_by)).size, ' not accepted by the Ops agent:',
  decisions.filter((d) => !d.sent).length);
if (exclude.size) console.log(`Excluded accounts: ${exclude.size}`);
