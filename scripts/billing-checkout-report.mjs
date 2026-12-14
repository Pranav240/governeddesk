// Upgrade phase 5: record the latest real Razorpay test-mode checkout (browser -> /billing/verify).
// Run from the repo root after paying once in the Plan panel:
//   node --env-file=.env.test scripts/billing-checkout-report.mjs [--out results/phase5_checkout.json]
// Saves no company ids or names: only order/payment ids (test mode), statuses and the event result.

import { createClient } from '@supabase/supabase-js';
import { writeFileSync } from 'node:fs';

const admin = createClient(process.env.SUPABASE_URL, process.env.SUPABASE_SECRET_KEY, { auth: { persistSession: false } });
const outIdx = process.argv.indexOf('--out');
const OUT = outIdx > 0 ? process.argv[outIdx + 1] : 'results/phase5_checkout.json';

const paid = await admin.from('billing_orders').select('order_id, company_id, amount_paise, status, payment_id, created_at, paid_at')
  .eq('status', 'paid').order('paid_at', { ascending: false }).limit(1).maybeSingle();
if (paid.error || !paid.data) {
  console.error('No paid order yet. Pay once in the Plan panel (test mode) first.');
  process.exit(1);
}
const o = paid.data;
const events = (await admin.from('billing_events').select('event_id, event_type, result, received_at').eq('order_id', o.order_id)
  .order('received_at')).data ?? [];
const phaseIdx = process.argv.indexOf('--phase');
// Webhook events come from Razorpay itself (order.paid / payment.captured); checkout.verify is the browser.
const webhook = events.filter((e) => e.event_type === 'order.paid' || e.event_type === 'payment.captured');
const plan = (await admin.from('companies').select('plan').eq('id', o.company_id).single()).data?.plan;
const upgraded = events.filter((e) => e.result === 'upgraded').length;
const out = {
  phase: phaseIdx > 0 ? process.argv[phaseIdx + 1] : 5,
  date: new Date().toISOString().slice(0, 10),
  provider: 'Razorpay test mode (Checkout in the browser, paid by hand with a test method)',
  order_id: o.order_id,
  payment_id: o.payment_id,
  amount_paise: o.amount_paise,
  seconds_order_to_paid: Math.round((new Date(o.paid_at) - new Date(o.created_at)) / 1000),
  events: events.map(({ event_type, result, received_at }) => ({ event_type, result,
    seconds_after_order: Math.round((new Date(received_at) - new Date(o.created_at)) / 1000) })),
  razorpay_webhook_events: webhook.length,
  plan_after: plan,
  pass: o.status === 'paid' && upgraded === 1 && plan === 'pro' && events.some((e) => e.event_type === 'checkout.verify'),
};
writeFileSync(OUT, JSON.stringify(out, null, 2) + '\n');
console.log(JSON.stringify(out, null, 1), `\nsaved ${OUT}`);
process.exit(out.pass ? 0 : 1);
