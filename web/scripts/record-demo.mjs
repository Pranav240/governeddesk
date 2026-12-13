// Upgrade phase 8: record the Ask page streaming real answers, as PNG frames for the README demo GIF.
// Needs the local API on http://localhost:8000 and the web app on http://localhost:3000, and ../.env.test.
//   node scripts/record-demo.mjs <frames-dir>          (from web/)
// Creates a throwaway user (eval-gif-*, left out of pilot reports) and company, uploads the made-up
// Pebble & Pine returns policy (docs/pilot-samples), ingests it, asks 3 questions in a headless browser
// while taking a screenshot every 150 ms, then deletes the user, company and file. Real model calls:
// 2 answers + 1 refusal (about $0.001). Frames are named <n>-<ms>.png (ms = time since the first frame).
import { chromium } from "@playwright/test";
import { createClient } from "@supabase/supabase-js";
import { randomUUID } from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const OUT = process.argv[2];
if (!OUT) throw new Error("Usage: node scripts/record-demo.mjs <frames-dir>");
process.loadEnvFile(path.resolve("../.env.test"));
const { SUPABASE_URL: url, SUPABASE_PUBLISHABLE_KEY: pub, SUPABASE_SECRET_KEY: secret } = process.env;
const API = "http://localhost:8000";
const WEB = "http://localhost:3000";
const QUESTIONS = [
  "How long do I have to return a sofa?",
  "Can I return a candle I already lit?",
  "Do you price match other shops?",
];
const opts = { auth: { persistSession: false, autoRefreshToken: false } };
const admin = createClient(url, secret, opts);
const stamp = Date.now();
const created = { user: null, company: null, file: null };
fs.mkdirSync(OUT, { recursive: true });

let n = 0;
let t0 = 0;
async function shoot(page) {
  if (!t0) t0 = Date.now();
  await page.screenshot({ path: path.join(OUT, `${String(n++).padStart(4, "0")}-${Date.now() - t0}.png`) });
}

try {
  const email = `eval-gif-${stamp}@example.com`;
  const password = randomUUID();
  const u = await admin.auth.admin.createUser({ email, password, email_confirm: true });
  if (u.error) throw new Error(`createUser: ${u.error.message}`);
  created.user = u.data.user.id;
  const user = createClient(url, pub, opts);
  const si = await user.auth.signInWithPassword({ email, password });
  if (si.error) throw new Error(`signIn: ${si.error.message}`);
  const co = await user.rpc("create_company", { company_name: "Pebble & Pine (made-up demo)" });
  if (co.error) throw new Error(`create_company: ${co.error.message}`);
  created.company = co.data;
  const text = fs.readFileSync(path.resolve("../docs/pilot-samples/returns-policy.md"));
  const storagePath = `${co.data}/${randomUUID()}-returns-policy.md`;
  const up = await user.storage.from("policy-docs").upload(storagePath, new Blob([text], { type: "text/markdown" }));
  if (up.error) throw new Error(`upload: ${up.error.message}`);
  created.file = storagePath;
  const doc = await user.from("documents")
    .insert({ company_id: co.data, title: "Returns policy", storage_path: storagePath }).select().single();
  if (doc.error) throw new Error(`document: ${doc.error.message}`);
  const ing = await fetch(`${API}/ingest/${doc.data.id}`, {
    method: "POST", headers: { Authorization: `Bearer ${si.data.session.access_token}` },
  });
  if (ing.status !== 200) throw new Error(`ingest: ${ing.status} ${await ing.text()}`);

  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1000, height: 1000 }, colorScheme: "light" });
  await page.goto(`${WEB}/auth/login`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Login" }).click();
  await page.waitForURL("**/documents", { timeout: 60_000 });
  await page.goto(`${WEB}/ask`);
  await page.getByLabel("Question").waitFor();
  // Hide the Next.js dev badge and zoom out, so the question and the whole answer fit in one frame.
  await page.addStyleTag({ content: "nextjs-portal{display:none!important} html{zoom:0.8}" });
  await page.getByText("Your question").evaluate((el) => window.scrollTo(0, el.getBoundingClientRect().top * 0.8 + window.scrollY - 24));

  const labels = ["Verified", "Retracted", "Not in Policy", "Refused"];
  const outcomes = [];
  for (const q of QUESTIONS) {
    await page.getByLabel("Question").fill(q);
    await shoot(page);
    const before = await Promise.all(labels.map((l) => page.getByText(l, { exact: true }).count()));
    await page.getByRole("button", { name: "Ask", exact: true }).click();
    const end = Date.now() + 30_000;
    let label = null;
    while (Date.now() < end && !label) {
      await shoot(page);
      const now = await Promise.all(labels.map((l) => page.getByText(l, { exact: true }).count()));
      const i = now.findIndex((c, k) => c > before[k]);
      if (i >= 0) label = labels[i];
      else await page.waitForTimeout(150);
    }
    outcomes.push({ question: q, label });
    for (let k = 0; k < 8; k++) { await shoot(page); await page.waitForTimeout(250); } // hold on the result
  }
  await browser.close();
  fs.writeFileSync(path.join(OUT, "outcomes.json"), JSON.stringify({ frames: n, outcomes }, null, 2));
  console.log(JSON.stringify({ frames: n, outcomes }, null, 2));
} finally {
  if (created.file) await admin.storage.from("policy-docs").remove([created.file]);
  if (created.company) await admin.from("companies").delete().eq("id", created.company);
  if (created.user) await admin.auth.admin.deleteUser(created.user);
}
