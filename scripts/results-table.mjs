// Upgrade phase 8: build the README results table from results/*.json only (no numbers typed by hand).
//   node scripts/results-table.mjs            -> writes results/TABLE.md and prints it
// Every row names the file and field it came from. Targets that were missed are shown as missed.
import { readFileSync, writeFileSync } from 'node:fs';

const R = (f) => JSON.parse(readFileSync(new URL(`../results/${f}`, import.meta.url), 'utf8'));
const base = R('baseline.json');
const stream = R('phase2_stream.json');
const cache = R('phase3_cache.json');
const iso3 = R('phase3_isolation.json');
const down = R('phase3_redis_down.json');
const rls4 = R('phase4_rls.json');
const rls5 = R('phase5_rls.json');
const bill = R('phase5_billing.json');
const pay = R('phase5_checkout.json');
const tr6 = R('phase6_transcripts.json');
const web6 = R('phase6_web.json');
const az = R('phase7_azure.json');
const azEv = R('phase7_azure_events.json');
const tests = R('phase8_tests.json');
const live = R('cloud_extras.json');
const hook = R('cloud_webhook.json');

const s = (ms) => `${(ms / 1000).toFixed(2)} s`;
const usd = (x) => `$${Number(x).toFixed(6).replace(/0+$/, '').replace(/\.$/, '')}`;
const list = (xs, f = (x) => x) => xs.map(f).join(' / ');
const rows = [];
const row = (what, before, after, source) => rows.push(`| ${what} | ${before} | ${after} | ${source} |`);

// Streaming (phase 2) vs baseline: same 30 queries.
const t = stream.thresholds;
row('Time to first token, p50 (answered)', s(base.ttft_ms_answered.p50), `${s(stream.ttft_ms_answered.p50)} (target ${s(t.ttft_p50_answered_ms.max)}: ${t.ttft_p50_answered_ms.pass ? 'met' : 'missed'})`,
  '`baseline.json`, `phase2_stream.json` ttft_ms_answered');
row('Time to first token, p95 (answered)', s(base.ttft_ms_answered.p95), `${s(stream.ttft_ms_answered.p95)} (target ${s(t.ttft_p95_answered_ms.max)}: ${t.ttft_p95_answered_ms.pass ? 'met' : 'missed'})`,
  'same, p95');
row('Full answer, p50 (answered)', s(base.total_ms_answered.p50), s(stream.total_ms_answered.p50), 'total_ms_answered');
row('Same outcome as baseline (of 30)', '-', `${stream.same_outcome_as_baseline} (${stream.outcome_changes.length} change: ${stream.outcome_changes.map((c) => `${c.id} ${c.baseline} -> ${c.now}`).join(', ')})`,
  '`phase2_stream.json` same_outcome_as_baseline');
row('Model cost, 30 queries', usd(base.cost_usd.total), usd(stream.cost_usd.total), 'cost_usd.total');

// Cache and rate limit (phase 3).
row('Retrieval cache hit rate (100-query replay, best possible 0.5)', '-', `${cache.hit_rate} (${cache.hits} hits, ${cache.false_hits_on_new} false hits)`,
  '`phase3_cache.json` hit_rate');
row('Retrieval time, p50: miss vs hit', `${cache.retrieval_ms_miss.p50} ms`, `${cache.retrieval_ms_hit.p50} ms`, 'retrieval_ms_miss / _hit');
row('Full ask p50: miss vs hit', s(cache.total_ms_miss.p50), s(cache.total_ms_hit.p50), 'total_ms_miss / _hit (the model call dominates)');
row('Model cost saved by the cache', '-', `${usd(cache.model_cost_saved_usd)} (${cache.model_cost_saved_note})`, 'model_cost_saved_usd');
const rl = cache.rate_limit_test;
const ok = rl.requests.filter((r) => r.status === 200).length;
const limited = rl.requests.filter((r) => r.status === 429).length;
row(`Rate limit (${rl.limit} asks / ${rl.window_s} s), ${rl.requests.length} fast asks`, 'no limit', `${ok} x 200, then ${limited} x 429 with Retry-After`, 'rate_limit_test');
row('Ask with Redis down (first ask)', s(down.before_fix_first_ask_ms) + ' (before fix)', `${list(down.asks, (a) => s(a.total_ms))}, all ${down.asks.every((a) => a.status === 200) ? '200' : 'NOT 200'}`,
  '`phase3_redis_down.json`');

// Isolation counts.
row('RLS isolation suite (Supabase)', `${base.tests.rls_isolation.passed}/${base.tests.rls_isolation.passed + base.tests.rls_isolation.failed}`,
  `${rls4.passed}/${rls4.passed + rls4.failed} (phase 4), ${rls5.passed}/${rls5.passed + rls5.failed} (phase 5), ${tests.rls_isolation.passed}/${tests.rls_isolation.passed + tests.rls_isolation.failed} (end)`,
  '`baseline.json` tests, `phase4_rls.json`, `phase5_rls.json`, `phase8_tests.json`');
row('Redis cache + rate limit isolation (live)', '-', `${iso3.passed}/${iso3.passed + iso3.failed}`, '`phase3_isolation.json`');
row('Billing checks (live, Razorpay test mode)', '-', `${bill.passed}/${bill.total}; one real test Checkout paid in ${pay.seconds_order_to_paid} s, plan ${pay.plan_after}`,
  '`phase5_billing.json`, `phase5_checkout.json`');
row('MongoDB transcript isolation (live)', '-', `${tr6.passed}/${tr6.total}`, '`phase6_transcripts.json`');
const azChecks = az.runs.reduce((n, r) => n + r.passed, 0);
const azTotal = az.runs.reduce((n, r) => n + r.passed + r.failed, 0);
row('Azure vs Cloud Run checks (incl. user B searching company A = 0 chunks)', '-', `${azChecks}/${azTotal} over ${az.runs.length} runs`, '`phase7_azure.json`');
row('API tests (offline)', `${base.tests.api_pytest.passed} passed`, `${tests.api_pytest.passed} passed, ${tests.api_pytest.failed} failed`, '`baseline.json`, `phase8_tests.json`');
row('Storage limits / webhook receiver tests', '-', `${tests.storage_limits.passed}/${tests.storage_limits.passed + tests.storage_limits.failed}, ${tests.webhooks.passed}/${tests.webhooks.passed + tests.webhooks.failed}`, '`phase8_tests.json`');
row('Web tests (Playwright)', '0', `${web6.playwright.expected} passed, ${web6.playwright.unexpected} failed`, '`phase6_web.json`');

// Live on Cloud Run after the upgrade (Secret Manager): $0 checks and one real Razorpay test payment.
row('Live API checks: transcripts isolation, test checkout, webhook signature, rate limit', '-', `${live.passed}/${live.passed + live.failed}`,
  '`cloud_extras.json`');
const firstHook = hook.events.find((e) => e.event_type !== 'checkout.verify');
row('Real Razorpay webhook to the live API (test payment)', 'never sent (needed a public URL)',
  `${hook.razorpay_webhook_events} events; ${firstHook.event_type} upgraded ${firstHook.seconds_after_order} s after the order; others applied once only`,
  '`cloud_webhook.json`');

// Cold starts (phase 7).
const cold = az.runs.map((r) => r.cold);
const pulls = azEv.events.filter((e) => e.reason === 'PulledImage').map((e) => Number(/in ([\d.]+)s/.exec(e.msg)?.[1]));
row('Azure Container Apps: first request after 21 min idle', '-', `${list(cold, (c) => s(c.azure.health_ms))} (image pulled each time: ${list(pulls.slice(-cold.length), (p) => `${p.toFixed(1)} s`)}; first deploy ${pulls[0].toFixed(1)} s)`,
  '`phase7_azure.json` cold, `phase7_azure_events.json`');
row('Cloud Run: first request after 21 min idle', '-', `${list(cold, (c) => s(c.cloudrun.health_ms))} (not cold: kept warm by the 5-min uptime check)`, '`phase7_azure.json` cold');
const p50 = (p, route) => list(az.runs, (r) => r.warm[p][route].p50);
row('Warm /search p50 (ms), Azure vs Cloud Run', p50('cloudrun', 'search') + ' (Cloud Run)', p50('azure', 'search') + ' (Azure)', '`phase7_azure.json` warm');

const md = `<!-- Generated by scripts/results-table.mjs from results/*.json. Do not edit by hand. -->
| Measure | Before / baseline | After | Source |
|---|---|---|---|
${rows.join('\n')}
`;
writeFileSync(new URL('../results/TABLE.md', import.meta.url), md);

// Also refresh the copy in README.md between the markers, so the README never drifts from results/.
const readmeUrl = new URL('../README.md', import.meta.url);
const readme = readFileSync(readmeUrl, 'utf8');
const START = '<!-- results:start -->';
const END = '<!-- results:end -->';
const a = readme.indexOf(START);
const b = readme.indexOf(END);
if (a >= 0 && b > a) {
  writeFileSync(readmeUrl, `${readme.slice(0, a + START.length)}\n${md}${readme.slice(b)}`);
  console.log('README.md table refreshed');
} else {
  console.log('README.md has no results markers; only results/TABLE.md written');
}
console.log(md);
