import { expect, test, type Browser } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { safeNext } from "../lib/safe-next";
import { adminClient, readRun } from "./run-env";

// Upgrade phase 4: invites and Google users. A real Google round trip cannot be scripted, so these
// users are created with app_metadata.provider = "google" (the field the database and pages read)
// and log in with a password. The admin is the run's email user (global setup).

const made: string[] = [];

async function googleUser(tag: string) {
  const email = `eval-e2e-google-${tag}-${Date.now()}@example.com`;
  const password = randomUUID();
  const { data, error } = await adminClient().auth.admin.createUser({
    email,
    password,
    email_confirm: true,
    app_metadata: { provider: "google", providers: ["google"] },
  });
  if (error) throw new Error(`createUser: ${error.message}`);
  made.push(data.user.id);
  return { email, password };
}

async function loginFresh(browser: Browser, email: string, password: string) {
  const context = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const page = await context.newPage();
  await page.goto("/auth/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Login", exact: true }).click();
  await page.waitForURL("**/onboarding", { timeout: 60_000 });
  return { context, page };
}

test.afterAll(async () => {
  const admin = adminClient();
  for (const id of made) await admin.auth.admin.deleteUser(id);
});

test("login page offers Google sign-in", async ({ browser }) => {
  const context = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const page = await context.newPage();
  await page.goto("/auth/login");
  await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible();
  await context.close();
});

test("callback without a sign-in code shows the error page", async ({ page }) => {
  await page.goto("/auth/callback?next=/documents");
  await expect(page).toHaveURL(/\/auth\/error/);
});

test("callback only follows same-site paths after sign-in", () => {
  expect(safeNext("/documents")).toBe("/documents");
  expect(safeNext("/ask?x=1")).toBe("/ask?x=1");
  for (const bad of ["//evil.example.com", "/\\evil.example.com", "https://evil.example.com", "evil", "", null]) {
    expect(safeNext(bad)).toBe("/documents");
  }
});

test("admin invites and revokes from the documents page", async ({ page }) => {
  const email = `eval-e2e-revoke-${Date.now()}@example.com`;
  await page.goto("/documents");
  const panel = page.locator("section", { has: page.getByRole("heading", { name: "Invite people" }) });
  await panel.getByLabel("Email").fill(email.toUpperCase());
  await panel.getByLabel("Role").selectOption("approver");
  await panel.getByRole("button", { name: "Invite", exact: true }).click();
  await expect(panel.getByText(`Invite saved for ${email}`)).toBeVisible();
  await expect(panel.getByText(email, { exact: true })).toBeVisible();
  await panel.getByRole("button", { name: `Revoke invite for ${email}` }).click();
  await expect(panel.getByText(email, { exact: true })).toHaveCount(0);
});

test("Google user with no invite is told to ask an admin and cannot create a company", async ({ browser }) => {
  const g = await googleUser("none");
  const { context, page } = await loginFresh(browser, g.email, g.password);
  await expect(page.getByRole("heading", { name: "Ask your admin for an invite" })).toBeVisible();
  await expect(page.getByLabel("Company name")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Join the demo shop" })).toHaveCount(0);
  await context.close();
});

test("Google user joins the company that invited them", async ({ page, browser }) => {
  const run = readRun();
  const g = await googleUser("join");
  await page.goto("/documents");
  const panel = page.locator("section", { has: page.getByRole("heading", { name: "Invite people" }) });
  await panel.getByLabel("Email").fill(g.email);
  await panel.getByLabel("Role").selectOption("agent");
  await panel.getByRole("button", { name: "Invite", exact: true }).click();
  await expect(panel.getByText(`Invite saved for ${g.email}`)).toBeVisible();

  const { context, page: gp } = await loginFresh(browser, g.email, g.password);
  await expect(gp.getByRole("heading", { name: "Join your company" })).toBeVisible();
  await gp.getByRole("button", { name: `Join ${run.companyName}` }).click();
  await gp.waitForURL("**/documents");
  await expect(gp.getByRole("heading", { name: run.companyName })).toBeVisible();
  await expect(gp.getByText("Your role: agent")).toBeVisible();
  await context.close();
});
