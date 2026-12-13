// GovernedDesk: Row Level Security test against your real Supabase project.
// Run from the repo root:  npm run test:rls
// Creates 6 throwaway users and up to 6 companies, runs 71 checks, then deletes everything.

import { createClient } from '@supabase/supabase-js';
import { randomUUID } from 'node:crypto';
import { writeFileSync } from 'node:fs';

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
const results = []; // saved with --out <file>
const outIdx = process.argv.indexOf('--out');
const OUT = outIdx > 0 ? process.argv[outIdx + 1] : null;

function check(name, ok, detail = '') {
  results.push({ name, ok: !!ok });
  if (ok) { passed++; console.log(`PASS  ${name}`); }
  else { failed++; console.log(`FAIL  ${name}  ${detail}`); }
}

const none = (res) => !res.error && (res.data?.length ?? 0) === 0; // allowed query, zero rows
const txt = (s) => new Blob([s], { type: 'text/plain' });

// google: marks the account as created by Google sign-in (app_metadata.provider), the same field the
// database reads. A real Google round trip cannot be scripted; the token's claims are what RLS sees.
async function makeUser(tag, { google = false } = {}) {
  const email = `rls-${tag}-${run}@example.com`;
  const password = randomUUID();
  const extra = google ? { app_metadata: { provider: 'google', providers: ['google'] } } : {};
  const { data, error } = await admin.auth.admin.createUser({ email, password, email_confirm: true, ...extra });
  if (error) throw new Error(`createUser ${tag}: ${error.message}`);
  created.users.push(data.user.id);
  const client = createClient(SUPABASE_URL, PUB, opts);
  const { error: e2 } = await client.auth.signInWithPassword({ email, password });
  if (e2) throw new Error(`signIn ${tag}: ${e2.message}`);
  return { id: data.user.id, email, client };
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

  // ---- chunks: own company yes, other company no ----
  if (docA) {
    const ch = await admin.from('document_chunks')
      .insert({ company_id: coA, document_id: docA.id, chunk_index: 0, content: 'Refunds within 30 days.' });
    if (ch.error) throw new Error(`backend chunk insert: ${ch.error.message}`);
    const r20 = await a.client.from('document_chunks').select('id').eq('company_id', coA);
    check('20 A can read own company chunks', r20.data?.length === 1, JSON.stringify(r20.data ?? r20.error));
    check('21 B cannot read A chunks',
      none(await b.client.from('document_chunks').select('id').eq('company_id', coA)));
  }

  // ---- other company: no rename, edit or delete ----
  const nameA = `Acme ${run}`;
  const nameNow = async () => (await admin.from('companies').select('name').eq('id', coA).single()).data?.name;
  const fileStillThere = async () => !(await a.client.storage.from(BUCKET).download(pathA)).error;

  const r22 = await b.client.from('companies').update({ name: 'Hacked by B' }).eq('id', coA).select();
  check('22 B cannot rename company A', (r22.data?.length ?? 0) === 0 && (await nameNow()) === nameA);

  if (docA) {
    const r23 = await b.client.from('documents').update({ title: 'Hacked' }).eq('id', docA.id).select();
    check('23 B cannot edit A documents', (r23.data?.length ?? 0) === 0);
    const r24 = await b.client.from('documents').delete().eq('id', docA.id).select();
    const still24 = await a.client.from('documents').select('id').eq('id', docA.id);
    check('24 B cannot delete A documents', (r24.data?.length ?? 0) === 0 && still24.data?.length === 1);
  }

  const r25 = await b.client.storage.from(BUCKET).remove([pathA]);
  check('25 B cannot delete A file', (r25.data?.length ?? 0) === 0 && (await fileStillThere()));

  // ---- agent role limits ----
  const r26 = await c.client.from('companies').update({ name: 'Renamed by agent' }).eq('id', coA).select();
  check('26 Agent C cannot rename company A', (r26.data?.length ?? 0) === 0 && (await nameNow()) === nameA);

  const r27 = await c.client.storage.from(BUCKET).remove([pathA]);
  check('27 Agent C cannot delete A file', (r27.data?.length ?? 0) === 0 && (await fileStillThere()));

  // ---- week 6: agent requests, decisions, Ops link, webhook log (written by backend only) ----
  const req = await admin.from('assist_requests').insert({
    company_id: coA, created_by: a.id, text: 'Refund order 1', route: 'ops', status: 'ops_paused',
    ops_run_id: `rls-run-${run}`,
  }).select().single();
  if (req.error) throw new Error(`seed request: ${req.error.message}`);
  const dec = await admin.from('decisions').insert({
    request_id: req.data.id, company_id: coA, ops_run_id: `rls-run-${run}`, decision: 'reject',
    proposed_action: { action: 'refund', args: { amount: 1 } }, decided_by: a.id,
  }).select().single();
  if (dec.error) throw new Error(`seed decision: ${dec.error.message}`);
  const evId = `rls-event-${run}`;
  const ev = await admin.from('webhook_events').insert({ event_id: evId, run_id: `rls-run-${run}`, event_type: 'run.paused' });
  if (ev.error) throw new Error(`seed webhook event: ${ev.error.message}`);
  const statusNow = async () =>
    (await admin.from('assist_requests').select('status').eq('id', req.data.id).single()).data?.status;

  const r29 = await a.client.from('assist_requests').select('id').eq('id', req.data.id);
  check('29 A can read own agent requests', r29.data?.length === 1, JSON.stringify(r29.data ?? r29.error));
  check('30 B cannot read A agent requests', none(await b.client.from('assist_requests').select('id').eq('company_id', coA)));
  const r31 = await a.client.from('decisions').select('id').eq('id', dec.data.id);
  check('31 A can read own decisions', r31.data?.length === 1, JSON.stringify(r31.data ?? r31.error));
  check('32 B cannot read A decisions', none(await b.client.from('decisions').select('id').eq('company_id', coA)));
  const r33 = await c.client.from('assist_requests').select('id').eq('id', req.data.id);
  check('33 Agent C can read company A requests', r33.data?.length === 1, JSON.stringify(r33.data ?? r33.error));
  const r34 = await a.client.from('assist_requests')
    .insert({ company_id: coA, text: 'fake', route: 'answer', status: 'answered' });
  check('34 A cannot insert an agent request directly', !!r34.error);
  const r35 = await a.client.from('assist_requests').update({ status: 'ops_committed' }).eq('id', req.data.id).select();
  check('35 A cannot change a request status directly',
    (r35.error || (r35.data?.length ?? 0) === 0) && (await statusNow()) === 'ops_paused');
  const r36 = await a.client.from('decisions').insert({
    request_id: req.data.id, company_id: coA, ops_run_id: `rls-run2-${run}`, decision: 'approve',
    proposed_action: {},
  });
  check('36 A cannot insert a decision directly', !!r36.error);
  const r37 = await a.client.from('ops_links').insert({ company_id: coA, ops_tenant_id: `rls-tenant-${run}` });
  check('37 Admin A cannot link own company to an Ops tenant', !!r37.error);
  check('38 A cannot read the webhook event log',
    (await a.client.from('webhook_events').select('event_id').eq('event_id', evId)).data?.length !== 1);
  const r39 = await b.client.from('decisions').delete().eq('id', dec.data.id).select();
  const decStill = await admin.from('decisions').select('id').eq('id', dec.data.id);
  check('39 B cannot delete A decisions', (r39.data?.length ?? 0) === 0 && decStill.data?.length === 1);
  const anonClient = createClient(SUPABASE_URL, PUB, opts);
  check('40 Signed-out user reads no agent requests',
    ((await anonClient.from('assist_requests').select('id')).data?.length ?? 0) === 0);
  await admin.from('webhook_events').delete().eq('event_id', evId);

  // ---- week 8: model usage caps (written by backend only) ----
  const use = await admin.rpc('reserve_model_call', {
    p_user: a.id, p_company: coA, p_route: 'ask', p_user_daily_calls: 1000, p_daily_usd: 1000, p_total_usd: 1000,
  });
  if (use.error || !use.data?.ok) throw new Error(`seed usage: ${use.error?.message ?? JSON.stringify(use.data)}`);
  check('41 A cannot read the model usage log, even own rows',
    (await a.client.from('model_usage').select('id').eq('id', use.data.id)).data?.length !== 1);
  const r42 = await a.client.rpc('reserve_model_call', {
    p_user: a.id, p_company: coA, p_route: 'ask', p_user_daily_calls: 1000, p_daily_usd: 1000, p_total_usd: 1000,
  });
  const r42b = await a.client.from('model_usage').delete().eq('id', use.data.id).select();
  const useStill = await admin.from('model_usage').select('id').eq('id', use.data.id);
  check('42 A cannot reserve calls or delete usage rows directly',
    !!r42.error && (r42b.data?.length ?? 0) === 0 && useStill.data?.length === 1);
  await admin.from('model_usage').delete().eq('id', use.data.id);

  // ---- week 11: shared demo company (visitors join as approvers) ----
  // A throwaway demo company of the test's own; the real demo (older) stays untouched.
  const demo = await admin.from('companies').insert({ name: `Demo ${run}`, is_demo: true }).select('id').single();
  if (demo.error) throw new Error(`demo company: ${demo.error.message}`);
  const coDemo = demo.data.id; created.companies.push(coDemo);
  const demoDoc = await admin.from('documents')
    .insert({ company_id: coDemo, title: 'Demo policy', storage_path: `${coDemo}/demo-policy.txt`, uploaded_by: null })
    .select('id').single();
  if (demoDoc.error) throw new Error(`demo document: ${demoDoc.error.message}`);
  const d = await makeUser('d'); // visitor with no company

  const r43 = await d.client.rpc('join_demo_company', { cid: coA });
  check('43 A visitor cannot join a company that is not a demo', !!r43.error);
  const r44 = await d.client.rpc('join_demo_company', { cid: coDemo });
  const dRole = await d.client.from('memberships').select('role').eq('company_id', coDemo).eq('user_id', d.id);
  check('44 A visitor joins the demo company as approver only',
    !r44.error && dRole.data?.length === 1 && dRole.data[0].role === 'approver', JSON.stringify(r44.error ?? dRole.data));
  const r45a = await d.client.from('documents')
    .insert({ company_id: coDemo, title: 'x', storage_path: `${coDemo}/x.txt`, uploaded_by: d.id }).select();
  const r45b = await d.client.from('documents').delete().eq('id', demoDoc.data.id).select();
  const demoDocStill = await admin.from('documents').select('id').eq('id', demoDoc.data.id);
  check('45 Demo approver cannot add or delete demo documents',
    !!r45a.error && (r45b.data?.length ?? 0) === 0 && demoDocStill.data?.length === 1);
  const r46a = await d.client.from('documents').select('id').eq('company_id', coDemo);
  check('46 Demo member reads demo documents but not company A',
    r46a.data?.length === 1 && none(await d.client.from('documents').select('id').eq('company_id', coA)));
  const r47 = await a.client.from('companies').update({ is_demo: true }).eq('id', coA).select();
  const aStillNotDemo = await admin.from('companies').select('is_demo').eq('id', coA).single();
  check('47 Admin A cannot turn own company into a demo',
    (r47.data?.length ?? 0) === 0 && aStillNotDemo.data?.is_demo === false);
  const r48 = await a.client.rpc('join_demo_company', { cid: coDemo });
  check('48 A user who already has a company cannot join the demo', !!r48.error);
  const r49 = await anonClient.rpc('join_demo_company', { cid: coDemo });
  check('49 Signed-out user cannot join the demo', !!r49.error);

  // ---- week 12: in the demo each visitor sees only their own requests; normal companies share ----
  const e = await makeUser('e');
  const r50e = await e.client.rpc('join_demo_company', { cid: coDemo });
  if (r50e.error) throw new Error(`E joins demo: ${r50e.error.message}`);
  const seedReq = async (company, by, text) => {
    const r = await admin.from('assist_requests').insert({
      company_id: company, created_by: by, text, route: 'ops', status: 'ops_paused', ops_run_id: `rls-${text}-${run}`,
    }).select().single();
    if (r.error) throw new Error(`seed request ${text}: ${r.error.message}`);
    return r.data.id;
  };
  const reqD = await seedReq(coDemo, d.id, 'demo-d');
  const reqE = await seedReq(coDemo, e.id, 'demo-e');
  for (const [rid, by] of [[reqD, d.id], [reqE, e.id]]) {
    const r = await admin.from('decisions').insert({
      request_id: rid, company_id: coDemo, ops_run_id: `rls-dec-${rid}`, decision: 'approve',
      proposed_action: { action: 'refund', args: { amount: 1 } }, decided_by: by,
    });
    if (r.error) throw new Error(`seed demo decision: ${r.error.message}`);
  }
  const r50 = await d.client.from('assist_requests').select('id').eq('company_id', coDemo);
  check("50 Demo visitor D reads own demo request, not visitor E's",
    r50.data?.length === 1 && r50.data[0].id === reqD, JSON.stringify(r50.data ?? r50.error));
  const r51 = await d.client.from('decisions').select('request_id').eq('company_id', coDemo);
  check("51 Demo visitor D reads the decision on own request, not on E's",
    r51.data?.length === 1 && r51.data[0].request_id === reqD, JSON.stringify(r51.data ?? r51.error));
  const reqC = await seedReq(coA, c.id, 'company-a-by-c');
  const r52 = await a.client.from('assist_requests').select('id').eq('id', reqC);
  check('52 In a normal company, admin A still reads a request made by agent C', r52.data?.length === 1,
    JSON.stringify(r52.data ?? r52.error));

  // ---- upgrade phase 4: Google users get in only by invite (D6) ----
  const g = await makeUser('g', { google: true }); // Google user with no company
  const r53 = await g.client.rpc('create_company', { company_name: `Google co ${run}` });
  if (!r53.error && r53.data) created.companies.push(r53.data);
  check('53 Google user with no invite cannot create a company', !!r53.error && /invite/.test(r53.error.message),
    JSON.stringify(r53.error ?? r53.data));
  const r54 = await g.client.rpc('join_demo_company', { cid: coDemo });
  check('54 Google user with no invite cannot join the demo', !!r54.error && /invite/.test(r54.error.message));

  // A invites G (typed in capitals: stored lowercase) and someone else (H, no account).
  const invG = await a.client.rpc('create_invite', { cid: coA, invite_email: g.email.toUpperCase(), invite_role: 'approver' });
  if (invG.error) throw new Error(`create_invite G: ${invG.error.message}`);
  const invH = await a.client.rpc('create_invite', { cid: coA, invite_email: `rls-h-${run}@example.com`, invite_role: 'admin' });
  if (invH.error) throw new Error(`create_invite H: ${invH.error.message}`);
  const mine = await g.client.rpc('my_invites');
  check('55 Google user sees only the invite for their own email, not the table',
    !mine.error && mine.data?.length === 1 && mine.data[0].id === invG.data
      && none(await g.client.from('invites').select('id')), JSON.stringify(mine.data ?? mine.error));
  check('56 B cannot read A invites', none(await b.client.from('invites').select('id').eq('company_id', coA)));
  const r57 = await c.client.rpc('create_invite', { cid: coA, invite_email: `rls-x-${run}@example.com`, invite_role: 'admin' });
  check('57 Agent C cannot invite into own company (admins only)', !!r57.error);
  const r58 = await b.client.rpc('create_invite', { cid: coA, invite_email: b.email, invite_role: 'admin' });
  check('58 B cannot invite itself into company A', !!r58.error);
  const r59 = await g.client.rpc('accept_invite', { invite_id: invH.data });
  const gInA = async () => (await admin.from('memberships').select('role').eq('company_id', coA).eq('user_id', g.id)).data ?? [];
  check("59 Google user cannot accept an invite for another email", !!r59.error && (await gInA()).length === 0);
  const r60 = await g.client.rpc('accept_invite', { invite_id: invG.data });
  const gRole = await gInA();
  check('60 Google user accepts own invite and gets exactly the invited role',
    !r60.error && r60.data === coA && gRole.length === 1 && gRole[0].role === 'approver', JSON.stringify(r60.error ?? gRole));
  const r61 = await g.client.rpc('accept_invite', { invite_id: invG.data });
  check('61 An invite cannot be used twice', !!r61.error && /already used/.test(r61.error.message));
  const seedB = await admin.from('assist_requests').insert({
    company_id: coB, created_by: b.id, text: 'B request', route: 'ops', status: 'ops_paused', ops_run_id: `rls-b-${run}`,
  }).select('id').single();
  if (seedB.error) throw new Error(`seed B request: ${seedB.error.message}`);
  const gDocsA = await g.client.from('documents').select('id').eq('company_id', coA);
  check('62 Invited Google user reads company A documents but not B documents',
    (gDocsA.data?.length ?? 0) >= 1 && none(await g.client.from('documents').select('id').eq('company_id', coB)), JSON.stringify(gDocsA.data ?? gDocsA.error));
  check('63 Invited Google user cannot read B agent requests or decisions',
    none(await g.client.from('assist_requests').select('id').eq('company_id', coB))
      && none(await g.client.from('decisions').select('id').eq('company_id', coB)));
  // The API's cache check: it reads companies.doc_version as the user before any Redis key is built.
  check("64 Invited Google user cannot read company B's doc_version (cache key input)",
    none(await g.client.from('companies').select('doc_version').eq('id', coB)));
  const expired = await admin.from('invites')
    .insert({ company_id: coB, email: g.email, role: 'agent', expires_at: new Date(Date.now() - 60_000).toISOString() })
    .select('id').single();
  if (expired.error) throw new Error(`seed expired invite: ${expired.error.message}`);
  const r65 = await g.client.rpc('accept_invite', { invite_id: expired.data.id });
  const gInB = (await admin.from('memberships').select('role').eq('company_id', coB).eq('user_id', g.id)).data ?? [];
  check('65 An expired invite cannot be accepted', !!r65.error && /expired/.test(r65.error.message) && gInB.length === 0);
  const r66b = await b.client.from('invites').delete().eq('id', invH.data).select('id');
  const hStill = await admin.from('invites').select('id').eq('id', invH.data);
  const r66a = await a.client.from('invites').delete().eq('id', invH.data).select('id');
  check('66 B cannot revoke A invites; admin A can',
    (r66b.data?.length ?? 0) === 0 && hStill.data?.length === 1 && r66a.data?.length === 1, JSON.stringify(r66a.error));

  // ---- upgrade phase 5: plans and payments (written only by the API) ----
  const planOf = async (id) => (await admin.from('companies').select('plan').eq('id', id).single()).data?.plan;
  const r67 = await a.client.from('companies').update({ plan: 'pro' }).eq('id', coA).select();
  check("67 Admin A cannot change own company's plan", (r67.data?.length ?? 0) === 0 && (await planOf(coA)) === 'free',
    JSON.stringify(r67.data ?? r67.error));
  const orderId = `order_rls_${run}`;
  const ord = await admin.from('billing_orders').insert({ order_id: orderId, company_id: coA, plan: 'pro', amount_paise: 49900, created_by: a.id });
  if (ord.error) throw new Error(`seed billing order: ${ord.error.message}`);
  const r68 = await a.client.from('billing_orders').select('order_id').eq('company_id', coA);
  check('68 Admin A reads own billing orders; B cannot',
    r68.data?.length === 1 && none(await b.client.from('billing_orders').select('order_id').eq('company_id', coA)),
    JSON.stringify(r68.data ?? r68.error));
  check('69 Agent C cannot read company A billing orders (admins only)',
    none(await c.client.from('billing_orders').select('order_id').eq('company_id', coA)));
  const r70a = await a.client.from('billing_events').select('event_id');
  const r70b = await a.client.from('billing_orders').insert({ order_id: `order_fake_${run}`, company_id: coA, plan: 'pro', amount_paise: 1 });
  const r70c = await a.client.rpc('apply_paid_order', { p_event_id: `evt_rls_${run}`, p_event_type: 'order.paid',
    p_order_id: orderId, p_payment_id: 'pay_x', p_amount_paise: 49900 });
  check('70 Users cannot read billing events, write orders or mark an order paid',
    !!r70a.error && !!r70b.error && !!r70c.error && (await planOf(coA)) === 'free');
  const r71a = await a.client.from('plan_limits').select('plan');
  const r71b = await a.client.from('plan_limits').update({ daily_usd: 99 }).eq('plan', 'free').select();
  const freeCap = (await admin.from('plan_limits').select('daily_usd').eq('plan', 'free').single()).data?.daily_usd;
  check('71 Users read plan prices but cannot change them',
    r71a.data?.length === 2 && (r71b.data?.length ?? 0) === 0 && Number(freeCap) === 0.1, JSON.stringify(r71b.error ?? r71b.data));

  // ---- company limit: max 3 as admin (A already has 1) ----
  for (const n of [2, 3]) {
    const r = await a.client.rpc('create_company', { company_name: `Acme ${n} ${run}` });
    if (r.error) throw new Error(`create_company A #${n}: ${r.error.message}`);
    created.companies.push(r.data);
  }
  const r28 = await a.client.rpc('create_company', { company_name: `Acme 4 ${run}` });
  if (!r28.error && r28.data) created.companies.push(r28.data);
  check('28 A cannot create a 4th company', !!r28.error);
} catch (err) {
  failed++;
  console.error('SETUP ERROR:', err.message);
} finally {
  if (created.files.length) await admin.storage.from(BUCKET).remove(created.files);
  if (created.companies.length) await admin.from('companies').delete().in('id', created.companies);
  for (const id of created.users) await admin.auth.admin.deleteUser(id);
  console.log(`\n${passed} passed, ${failed} failed`);
  if (OUT) {
    writeFileSync(OUT, JSON.stringify({ date: new Date().toISOString().slice(0, 10), passed, failed, checks: results }, null, 2) + '\n');
    console.log(`saved ${OUT}`);
  }
  process.exit(failed ? 1 : 0);
}
