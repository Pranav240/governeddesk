// What to do with one webhook from the Ops agent. Pure logic: the database and the Ops API are
// passed in, so the tests can use fakes.
//
// The webhook is only a signal. Its body is checked, but the row is updated from a fresh signed
// GET /runs/{run_id} to the Ops agent, so the stored action, reason and draft reply always come
// from the Ops agent itself, and events arriving out of order cannot leave an old status behind.

import { verify } from './verify.mjs';

export const STATUS = {
  queued: 'ops_queued', running: 'ops_running', paused: 'ops_paused',
  committed: 'ops_committed', rejected: 'ops_rejected', failed: 'ops_failed',
};
const VIEW_FIELDS = ['proposed_action', 'reason_for_pause', 'critic_notes', 'reply_text', 'executed', 'decided_by', 'error', 'cost_usd'];
const ID = /^[A-Za-z0-9._:-]{1,200}$/;

const reply = (status, body) => ({ status, body });

/**
 * deps: { secret, db: { claimEvent, releaseEvent, findRequest, tenantOf, updateRequest }, opsGetRun, now? }
 * headers: lower-case header names. rawBody: Buffer.
 */
export async function handleWebhook(deps, headers, rawBody) {
  const refused = verify(deps.secret, headers['x-timestamp'], headers['x-signature'], rawBody, deps.now?.());
  if (refused) return reply(401, { error: refused });

  let ev;
  try {
    ev = JSON.parse(rawBody.toString('utf8'));
  } catch {
    return reply(400, { error: 'body is not JSON' });
  }
  for (const key of ['event_id', 'run_id', 'request_id']) {
    if (typeof ev?.[key] !== 'string' || !ID.test(ev[key])) return reply(400, { error: `bad ${key}` });
  }
  if (typeof ev.tenant_id !== 'string' || ev.tenant_id.length < 1 || ev.tenant_id.length > 200) {
    return reply(400, { error: 'bad tenant_id' });
  }
  if (typeof ev.event_type !== 'string' || !(ev.status in STATUS)) return reply(400, { error: 'bad status' });

  if (!(await deps.db.claimEvent(ev.event_id, ev.run_id, ev.event_type))) {
    return reply(200, { ok: true, duplicate: true });
  }
  try {
    // Our request_id is the row id we sent in POST /runs. The run id may not be stored yet if
    // the run failed before the API saved it, so the row is found by id and the run id checked.
    const row = await deps.db.findRequest(ev.request_id);
    if (!row || (row.ops_run_id && row.ops_run_id !== ev.run_id)) {
      await deps.db.releaseEvent(ev.event_id);
      return reply(404, { error: 'unknown run' });
    }
    const tenant = await deps.db.tenantOf(row.company_id);
    if (!tenant || tenant !== ev.tenant_id) {
      await deps.db.releaseEvent(ev.event_id);
      return reply(403, { error: 'tenant does not match' });
    }
    const run = await deps.opsGetRun(ev.run_id);
    if (run.request_id !== row.id || run.tenant_id !== tenant || !(run.status in STATUS)) {
      await deps.db.releaseEvent(ev.event_id);
      return reply(409, { error: 'run does not match the request' });
    }
    const ops = Object.fromEntries(VIEW_FIELDS.map((k) => [k, run[k] ?? null]));
    await deps.db.updateRequest(row.id, { status: STATUS[run.status], ops, ops_run_id: ev.run_id });
    return reply(200, { ok: true, status: STATUS[run.status] });
  } catch (err) {
    await deps.db.releaseEvent(ev.event_id); // let the Ops agent's retry try again
    return reply(500, { error: 'could not process the event' });
  }
}
