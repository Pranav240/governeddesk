import { createClient } from "@supabase/supabase-js";
import fs from "node:fs";
import path from "node:path";

// Secrets come from ../.env.test (never printed). Only setup and teardown use the secret key.
export function supabaseEnv() {
  const file = path.resolve(__dirname, "../../.env.test");
  if (fs.existsSync(file)) process.loadEnvFile(file);
  const url = process.env.SUPABASE_URL;
  const pub = process.env.SUPABASE_PUBLISHABLE_KEY;
  const secret = process.env.SUPABASE_SECRET_KEY;
  if (!url || !pub || !secret) throw new Error("Missing SUPABASE_* vars: fill in .env.test (see .env.test.example).");
  return { url, pub, secret };
}

export const opts = { auth: { persistSession: false, autoRefreshToken: false } };
export const adminClient = () => {
  const { url, secret } = supabaseEnv();
  return createClient(url, secret, opts);
};

export type Run = { userId: string; companyId: string; companyName: string };
export const RUN_FILE = path.resolve(__dirname, ".auth/run.json");
export const readRun = (): Run => JSON.parse(fs.readFileSync(RUN_FILE, "utf8"));
