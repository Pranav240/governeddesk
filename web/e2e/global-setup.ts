import { chromium, type FullConfig } from "@playwright/test";
import { createClient } from "@supabase/supabase-js";
import { randomUUID } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { adminClient, opts, RUN_FILE, supabaseEnv, type Run } from "./run-env";

// One throwaway user + company, logged in through the real login form. The name matches the
// pilot report's script-user pattern, so it never counts as a tester.
export default async function globalSetup(config: FullConfig) {
  const { url, pub } = supabaseEnv();
  const admin = adminClient();
  const stamp = Date.now();
  const email = `eval-e2e-${stamp}@example.com`;
  const password = randomUUID();

  const { data, error } = await admin.auth.admin.createUser({ email, password, email_confirm: true });
  if (error) throw new Error(`createUser: ${error.message}`);
  const userId = data.user.id;
  fs.mkdirSync(path.dirname(RUN_FILE), { recursive: true });
  fs.writeFileSync(RUN_FILE, JSON.stringify({ userId, companyId: "", companyName: "" }));

  const user = createClient(url, pub, opts);
  const si = await user.auth.signInWithPassword({ email, password });
  if (si.error) throw new Error(`signIn: ${si.error.message}`);
  const companyName = `E2E Co ${stamp}`;
  const co = await user.rpc("create_company", { company_name: companyName });
  if (co.error) throw new Error(`create_company: ${co.error.message}`);
  const run: Run = { userId, companyId: co.data as string, companyName };
  fs.writeFileSync(RUN_FILE, JSON.stringify(run));

  const baseURL = config.projects[0].use.baseURL!;
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto(`${baseURL}/auth/login`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Login" }).click();
  await page.waitForURL("**/documents", { timeout: 60_000 });
  await page.context().storageState({ path: path.resolve(__dirname, ".auth/state.json") });
  await browser.close();
}
