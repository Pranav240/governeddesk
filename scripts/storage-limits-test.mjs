// GovernedDesk: server-side upload limits on the policy-docs bucket.
// Run from the repo root:  npm run test:storage
// Bypasses the web form on purpose: the bucket must reject bad files even if a client lies.
// Creates 1 throwaway user and company, then deletes everything.

import { createClient } from '@supabase/supabase-js';
import { randomUUID } from 'node:crypto';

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

function check(name, ok, detail = '') {
  if (ok) { passed++; console.log(`PASS  ${name}`); }
  else { failed++; console.log(`FAIL  ${name}  ${detail}`); }
}

try {
  const email = `storage-${run}@example.com`;
  const password = randomUUID();
  const u = await admin.auth.admin.createUser({ email, password, email_confirm: true });
  if (u.error) throw new Error(`createUser: ${u.error.message}`);
  created.users.push(u.data.user.id);
  const user = createClient(SUPABASE_URL, PUB, opts);
  const s = await user.auth.signInWithPassword({ email, password });
  if (s.error) throw new Error(`signIn: ${s.error.message}`);

  const co = await user.rpc('create_company', { company_name: `Limits ${run}` });
  if (co.error) throw new Error(`create_company: ${co.error.message}`);
  created.companies.push(co.data);

  const put = async (name, bytes, contentType) => {
    const path = `${co.data}/${randomUUID()}-${name}`;
    const res = await user.storage.from(BUCKET)
      .upload(path, new Blob([bytes], { type: contentType }), { contentType, upsert: false });
    if (!res.error) created.files.push(path);
    return res;
  };

  const small = await put('ok.pdf', new Uint8Array(1024), 'application/pdf');
  check('01 1 KB PDF is accepted (control)', !small.error, small.error?.message);

  const big = await put('big.pdf', new Uint8Array(10 * 1024 * 1024 + 1), 'application/pdf');
  check('02 File over 10 MB is rejected', !!big.error);

  const exe = await put('tool.exe', new Uint8Array(1024), 'application/x-msdownload');
  check('03 .exe with its real content type is rejected', !!exe.error);

  const fake = await put('tool.exe', new Uint8Array(1024), 'application/pdf');
  check('04 .exe file name sent as application/pdf is rejected', !!fake.error,
    'bucket only checks the declared content type, not the file name');
} catch (err) {
  failed++;
  console.error('SETUP ERROR:', err.message);
} finally {
  if (created.files.length) await admin.storage.from(BUCKET).remove(created.files);
  if (created.companies.length) await admin.from('companies').delete().in('id', created.companies);
  for (const id of created.users) await admin.auth.admin.deleteUser(id);
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
}
