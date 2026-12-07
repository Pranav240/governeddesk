// GovernedDesk webhook receiver for the Ops Automation Agent (week 6).
//
//   node --env-file=.env src/server.mjs      (from webhooks/; listens on 127.0.0.1:8200)
//
// POST /ops-webhook: signed events (paused, committed, rejected, failed). Each one is checked,
// recorded once, then the request row is refreshed from the Ops agent and Supabase Realtime pushes
// the change to the approval page. Holds two secrets and nothing else: the HMAC secret shared
// with the Ops agent and the Supabase secret key. Logs event ids and outcomes, never bodies.

import { createServer } from 'node:http';
import { createClient } from '@supabase/supabase-js';
import { handleWebhook } from './handler.mjs';
import { sign } from './verify.mjs';
import { makeIdTokenHeader } from './idtoken.mjs';

const need = (name) => {
  const v = process.env[name];
  if (!v) { console.error(`Missing env var ${name}. Copy webhooks/.env.example to webhooks/.env.`); process.exit(2); }
  return v;
};
const SUPABASE_URL = need('SUPABASE_URL');
const SECRET_KEY = need('SUPABASE_SECRET_KEY');
const OPS_API_URL = need('OPS_API_URL').replace(/\/$/, '');
const HMAC_SECRET = need('OPS_HMAC_SECRET');
const idTokenHeader = makeIdTokenHeader(process.env.OPS_ID_TOKEN_AUDIENCE || ''); // set on Cloud Run only
const PORT = Number(process.env.PORT || 8200);
const HOST = process.env.HOST || '127.0.0.1';
const MAX_BODY = 64 * 1024;

const supabase = createClient(SUPABASE_URL, SECRET_KEY, { auth: { persistSession: false, autoRefreshToken: false } });

const db = {
  async claimEvent(eventId, runId, eventType) {
    const { error } = await supabase.from('webhook_events').insert({ event_id: eventId, run_id: runId, event_type: eventType });
    if (!error) return true;
    if (error.code === '23505') return false; // already handled
    throw new Error(`claimEvent: ${error.code}`);
  },
  async releaseEvent(eventId) {
    await supabase.from('webhook_events').delete().eq('event_id', eventId);
  },
  async findRequest(id) {
    if (!/^[0-9a-f-]{36}$/.test(id)) return null;
    const { data, error } = await supabase.from('assist_requests').select('id, company_id, ops_run_id').eq('id', id).maybeSingle();
    if (error) throw new Error(`findRequest: ${error.code}`);
    return data;
  },
  async tenantOf(companyId) {
    const { data, error } = await supabase.from('ops_links').select('ops_tenant_id').eq('company_id', companyId).maybeSingle();
    if (error) throw new Error(`tenantOf: ${error.code}`);
    return data?.ops_tenant_id ?? null;
  },
  async updateRequest(id, fields) {
    const { error } = await supabase.from('assist_requests').update(fields).eq('id', id);
    if (error) throw new Error(`updateRequest: ${error.code}`);
  },
};

async function opsGetRun(runId) {
  const ts = String(Math.floor(Date.now() / 1000));
  const res = await fetch(`${OPS_API_URL}/runs/${encodeURIComponent(runId)}`, {
    headers: { 'X-Timestamp': ts, 'X-Signature': sign(HMAC_SECRET, ts, Buffer.alloc(0)), ...(await idTokenHeader()) },
    signal: AbortSignal.timeout(10_000),
  });
  if (!res.ok) throw new Error(`GET run: HTTP ${res.status}`);
  return res.json();
}

const deps = { secret: HMAC_SECRET, db, opsGetRun };

const server = createServer((req, res) => {
  const send = (status, body) => {
    res.writeHead(status, { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' });
    res.end(JSON.stringify(body));
  };
  if (req.method === 'GET' && req.url === '/health') return send(200, { ok: true });
  if (req.method !== 'POST' || req.url !== '/ops-webhook') return send(404, { error: 'not found' });

  const chunks = [];
  let size = 0;
  req.on('data', (c) => {
    size += c.length;
    if (size > MAX_BODY) { send(413, { error: 'body too large' }); req.destroy(); return; }
    chunks.push(c);
  });
  req.on('end', async () => {
    if (size > MAX_BODY) return;
    const started = Date.now();
    const out = await handleWebhook(deps, req.headers, Buffer.concat(chunks));
    let id = '-';
    try { id = JSON.parse(Buffer.concat(chunks).toString('utf8')).event_id ?? '-'; } catch { /* not JSON */ }
    console.log(`${new Date().toISOString()} event ${String(id).slice(0, 64)} -> ${out.status} ${out.body.status ?? out.body.error ?? ''} ${Date.now() - started} ms`);
    send(out.status, out.body);
  });
});

server.listen(PORT, HOST, () => console.log(`webhook receiver on http://${HOST}:${PORT}/ops-webhook`));
