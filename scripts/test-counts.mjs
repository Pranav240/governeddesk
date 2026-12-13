// Upgrade phase 8: run the offline and isolation suites and save their counts to results/phase8_tests.json,
// so the README test numbers come from a saved file. Run from the repo root (needs .env.test, api/ venv):
//   node scripts/test-counts.mjs
// Playwright is not run here (it starts a dev server and a browser; heavy on the laptop): its count comes
// from web/e2e/.results/report.json, the last local run, and CI (pr-ci.yml) runs it on every PR.
import { execSync } from 'node:child_process';
import { readFileSync, writeFileSync, existsSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const run = (cmd, cwd = '.') => {
  try {
    return { out: execSync(cmd, { cwd, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'], maxBuffer: 64 << 20 }), exit: 0 };
  } catch (e) {
    return { out: `${e.stdout ?? ''}${e.stderr ?? ''}`, exit: e.status ?? 1 };
  }
};
const num = (re, text) => Number(re.exec(text)?.[1] ?? 0);
const tmp = mkdtempSync(join(tmpdir(), 'gd-counts-'));

const api = run('uv run pytest -q -p no:cacheprovider', 'api');
const rlsFile = join(tmp, 'rls.json');
const rls = run(`node --env-file=.env.test scripts/rls-test.mjs --out "${rlsFile}"`);
const rlsJson = existsSync(rlsFile) ? JSON.parse(readFileSync(rlsFile, 'utf8')) : { passed: 0, failed: -1 };
const storage = run('node --env-file=.env.test scripts/storage-limits-test.mjs');
const hooks = run('npm test', 'webhooks');
const pwFile = 'web/e2e/.results/report.json';
const pw = existsSync(pwFile) ? JSON.parse(readFileSync(pwFile, 'utf8')).stats : null;

const result = {
  what: 'Upgrade phase 8: test counts at the end of the upgrade',
  date_utc: new Date().toISOString(),
  commit: run('git rev-parse --short HEAD').out.trim(),
  api_pytest: { passed: num(/(\d+) passed/, api.out), failed: num(/(\d+) failed/, api.out), exit: api.exit },
  rls_isolation: { passed: rlsJson.passed, failed: rlsJson.failed, exit: rls.exit },
  storage_limits: { passed: num(/(\d+) passed/, storage.out), failed: num(/(\d+) failed/, storage.out), exit: storage.exit },
  webhooks: { passed: num(/pass (\d+)/, hooks.out), failed: num(/fail (\d+)/, hooks.out), exit: hooks.exit },
  playwright_last_local_run: pw && { passed: pw.expected, failed: pw.unexpected, flaky: pw.flaky, started: pw.startTime },
};
writeFileSync('results/phase8_tests.json', `${JSON.stringify(result, null, 2)}\n`);
console.log(JSON.stringify(result, null, 2));
const bad = [result.api_pytest, result.rls_isolation, result.storage_limits, result.webhooks].some((r) => r.exit !== 0 || r.failed !== 0);
process.exit(bad ? 1 : 0);
