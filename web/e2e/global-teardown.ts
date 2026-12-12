import fs from "node:fs";
import { adminClient, readRun, RUN_FILE } from "./run-env";

// Delete the throwaway company (memberships cascade) and user, even after failures.
export default async function globalTeardown() {
  if (!fs.existsSync(RUN_FILE)) return;
  const run = readRun();
  const admin = adminClient();
  if (run.companyId) await admin.from("companies").delete().eq("id", run.companyId);
  if (run.userId) await admin.auth.admin.deleteUser(run.userId);
  fs.rmSync(RUN_FILE);
}
