import { test } from 'node:test';
import assert from 'node:assert/strict';
import { handleWebhook } from '../src/handler.mjs';
import { sign, verify } from '../src/verify.mjs';

const SECRET = 'test-secret';
const NOW = 1_800_000_000;
const ROW = { id: '11111111-1111-1111-1111-111111111111', company_id: 'c1', ops_run_id: 'run1' };

function setup({ row = ROW, tenant = 'brightcart', run = {} } = {}) {
  const state = { events: new Set(), updates: [], released: [] };
  const db = {
    claimEvent: async (id) => (state.events.has(id) ? false : (state.events.add(id), true)),
    releaseEvent: async (id) => { state.events.delete(id); state.released.push(id); },
    findRequest: async (id) => (row && id === row.id ? { ...row } : null),
    tenantOf: async () => tenant,
    updateRequest: async (id, fields) => state.updates.push({ id, ...fields }),
  };
  const opsGetRun = async (runId) => ({
    run_id: runId, request_id: ROW.id, tenant_id: 'brightcart', status: 'paused',
    proposed_action: { action: 'refund', args: { amount: 720 } }, reason_for_pause: 'refund over $500',
    critic_notes: 'ok', reply_text: 'We will refund $720.', executed: false, ...run,
  });
  return { state, deps: { secret: SECRET, db, opsGetRun, now: () => NOW } };
}

function signed(body, { ts = String(NOW), secret = SECRET } = {}) {
  const raw = Buffer.from(JSON.stringify(body));
  return [{ 'x-timestamp': ts, 'x-signature': sign(secret, ts, raw) }, raw];
}

const EVENT = { event_id: 'ev1', event_type: 'run.paused', run_id: 'run1', request_id: ROW.id, tenant_id: 'brightcart', status: 'paused' };

test('signature: matches the Ops agent scheme and refuses tampering, wrong secret, old calls', () => {
  const raw = Buffer.from('{"a":1}');
  const ts = String(NOW);
  const good = sign(SECRET, ts, raw);
  assert.equal(verify(SECRET, ts, good, raw, NOW), null);
  assert.equal(verify(SECRET, ts, good, Buffer.from('{"a":2}'), NOW), 'bad signature');
  assert.equal(verify('other', ts, good, raw, NOW), 'bad signature');
  assert.equal(verify(SECRET, ts, good, raw, NOW + 301), 'timestamp too old or too far ahead');
  assert.equal(verify(SECRET, undefined, good, raw, NOW), 'missing signature headers');
  assert.equal(verify(SECRET, '12abc', good, raw, NOW), 'bad timestamp');
});

test('a good paused event updates the row from the Ops agent view', async () => {
  const { state, deps } = setup();
  const out = await handleWebhook(deps, ...signed(EVENT));
  assert.equal(out.status, 200);
  assert.equal(state.updates.length, 1);
  assert.equal(state.updates[0].status, 'ops_paused');
  assert.equal(state.updates[0].ops.reply_text, 'We will refund $720.');
});

test('unsigned or badly signed events change nothing', async () => {
  const { state, deps } = setup();
  const [headers, raw] = signed(EVENT, { secret: 'wrong' });
  assert.equal((await handleWebhook(deps, headers, raw)).status, 401);
  assert.equal((await handleWebhook(deps, {}, raw)).status, 401);
  assert.equal(state.updates.length, 0);
  assert.equal(state.events.size, 0);
});

test('a replayed event is handled once', async () => {
  const { state, deps } = setup();
  await handleWebhook(deps, ...signed(EVENT));
  const again = await handleWebhook(deps, ...signed(EVENT));
  assert.equal(again.status, 200);
  assert.equal(again.body.duplicate, true);
  assert.equal(state.updates.length, 1);
});

test('the status written is the Ops agent current one, not the event one', async () => {
  const { state, deps } = setup({ run: { status: 'committed', executed: true } });
  await handleWebhook(deps, ...signed(EVENT)); // old "paused" event arriving late
  assert.equal(state.updates[0].status, 'ops_committed');
});

test('unknown request, other run, wrong tenant, mismatched run are refused and released', async () => {
  for (const [opts, code] of [
    [{ row: null }, 404],
    [{ row: { ...ROW, ops_run_id: 'another-run' } }, 404],
    [{ tenant: 'someone-else' }, 403],
    [{ tenant: null }, 403],
    [{ run: { request_id: 'not-ours' } }, 409],
  ]) {
    const { state, deps } = setup(opts);
    const out = await handleWebhook(deps, ...signed(EVENT));
    assert.equal(out.status, code, JSON.stringify(opts));
    assert.equal(state.updates.length, 0);
    assert.deepEqual(state.released, ['ev1']);
  }
});

test('a row without a run id yet is accepted when the Ops agent confirms it', async () => {
  const { state, deps } = setup({ row: { ...ROW, ops_run_id: null }, run: { status: 'failed' } });
  const out = await handleWebhook(deps, ...signed({ ...EVENT, status: 'failed', event_type: 'run.failed' }));
  assert.equal(out.status, 200);
  assert.equal(state.updates[0].ops_run_id, 'run1');
  assert.equal(state.updates[0].status, 'ops_failed');
});

test('bad JSON and bad fields are 400; a failure releases the event for a retry', async () => {
  const { deps } = setup();
  const ts = String(NOW);
  const raw = Buffer.from('not json');
  assert.equal((await handleWebhook(deps, { 'x-timestamp': ts, 'x-signature': sign(SECRET, ts, raw) }, raw)).status, 400);
  assert.equal((await handleWebhook(deps, ...signed({ ...EVENT, run_id: '../x' }))).status, 400);
  assert.equal((await handleWebhook(deps, ...signed({ ...EVENT, status: 'weird' }))).status, 400);

  const failing = setup();
  failing.deps.opsGetRun = async () => { throw new Error('down'); };
  const out = await handleWebhook(failing.deps, ...signed(EVENT));
  assert.equal(out.status, 500);
  assert.deepEqual(failing.state.released, ['ev1']);
});
