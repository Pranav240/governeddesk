import { expect, test, type Page, type Route } from "@playwright/test";
import { FAKE_API } from "../playwright.config";
import { readRun } from "./run-env";

// Chat (Ask) page. The API is mocked; each test checks what the page sends and what it shows.

const SOURCES = [
  { n: 1, document_id: "d1", title: "Returns policy", page: 2, similarity: 0.71, content: "Customers have 30 days to return an item." },
  { n: 2, document_id: "d2", title: "Shipping policy", page: null, similarity: 0.55, content: "Standard shipping takes 5 days." },
];

const answered = (over: Record<string, unknown> = {}) => ({
  refused: false,
  reason: null,
  answer: "Customers have 30 days to return an item [1].",
  sources: SOURCES,
  citations: [1],
  top_similarity: 0.71,
  usage: { model: "claude-haiku-5-5", fallback: false, input_tokens: 900, output_tokens: 40, cost_usd: 0.0003 },
  retrieval: "vector",
  latency_ms: 2000,
  ...over,
});

const refused = {
  refused: true,
  reason: "not_in_sources",
  answer: "I can't answer that from your company's documents.",
  sources: SOURCES,
  citations: [],
  top_similarity: 0.52,
  usage: null,
  retrieval: "vector",
  latency_ms: 1500,
};

type Sent = { url: string; auth: string | undefined; body: unknown };

// Mock POST {FAKE_API}/ask; returns the list of requests the page sent.
async function mockAsk(page: Page, reply: (route: Route) => Promise<void>) {
  const sent: Sent[] = [];
  await page.route(`${FAKE_API}/**`, async (route) => {
    const req = route.request();
    if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    sent.push({ url: req.url(), auth: req.headers()["authorization"], body: req.postDataJSON() });
    await reply(route);
  });
  return sent;
}
const cors = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "authorization, content-type",
  "access-control-allow-methods": "POST, OPTIONS",
};
const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, headers: cors, contentType: "application/json", body: JSON.stringify(body) });

async function ask(page: Page, q: string) {
  await page.getByLabel("Question").fill(q);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
}

test.beforeEach(async ({ page }) => {
  await page.goto("/ask");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(readRun().companyName);
});

test("answered: sends company id, question and token; shows answer and only cited sources", async ({ page }) => {
  const sent = await mockAsk(page, (r) => json(r, answered()));
  await ask(page, "  How long do returns take?  ");

  await expect(page.getByText("Customers have 30 days to return an item [1].")).toBeVisible();
  await expect(page.getByText("Answered from policy")).toBeVisible();
  await expect(page.getByText("Returns policy, page 2")).toBeVisible();
  await expect(page.getByText("match 0.71")).toBeVisible();
  await expect(page.getByText("Shipping policy")).toHaveCount(0); // retrieved but not cited

  expect(sent).toHaveLength(1);
  expect(sent[0].url).toBe(`${FAKE_API}/ask`);
  expect(sent[0].body).toEqual({ company_id: readRun().companyId, question: "How long do returns take?" });
  expect(sent[0].auth).toMatch(/^Bearer ey/);
});

test("refused: shows Not in Policy with the reason and no sources", async ({ page }) => {
  await mockAsk(page, (r) => json(r, refused));
  await ask(page, "What is the CEO's salary?");

  await expect(page.getByText("Not in Policy", { exact: true })).toBeVisible();
  await expect(page.getByText("The closest documents don't contain the answer.")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Sources" })).toHaveCount(0);
});

test("API error: shows the detail from the API", async ({ page }) => {
  await mockAsk(page, (r) => json(r, { detail: "Daily limit reached. Try again tomorrow." }, 429));
  await ask(page, "How long do returns take?");
  await expect(page.getByText("Daily limit reached. Try again tomorrow.")).toBeVisible();
  await expect(page.getByText("Answered from policy")).toHaveCount(0);
});

test("API down: says it cannot reach the API", async ({ page }) => {
  await mockAsk(page, (r) => r.abort("connectionrefused"));
  await ask(page, "How long do returns take?");
  await expect(page.getByText(`Cannot reach the API at ${FAKE_API}. Is it running?`)).toBeVisible();
});

test("too short: no request is sent", async ({ page }) => {
  const sent = await mockAsk(page, (r) => json(r, answered()));
  await ask(page, " a ");
  await expect(page.getByText("Type a question first.")).toBeVisible();
  expect(sent).toHaveLength(0);
});

test("busy: button says Thinking and is disabled until the answer comes", async ({ page }) => {
  let release!: () => void;
  const gate = new Promise<void>((res) => (release = res));
  await mockAsk(page, async (r) => {
    await gate;
    await json(r, answered());
  });
  await ask(page, "How long do returns take?");
  const busy = page.getByRole("button", { name: "Thinking..." });
  await expect(busy).toBeDisabled();
  release();
  await expect(page.getByRole("button", { name: "Ask", exact: true })).toBeEnabled();
  await expect(page.getByText("Answered from policy")).toBeVisible();
});

test("history: kept after reload, newest first, older ones under Earlier", async ({ page }) => {
  let n = 0;
  await mockAsk(page, (r) => (++n === 1 ? json(r, refused) : json(r, answered())));
  await ask(page, "First question here?");
  await expect(page.getByText("Not in Policy", { exact: true })).toBeVisible();
  await ask(page, "Second question here?");
  await expect(page.getByText("Answered from policy")).toBeVisible();

  await page.reload();
  await expect(page.getByText("You asked: Second question here?")).toBeVisible();
  const earlier = page.locator("section", { has: page.getByRole("heading", { name: "Earlier in this tab" }) });
  await expect(earlier.getByText("First question here?")).toBeVisible();
});

test("fallback model: shows the backup-model warning", async ({ page }) => {
  await mockAsk(page, (r) =>
    json(r, answered({ usage: { model: "vertex_ai/gemini", fallback: true, input_tokens: 1, output_tokens: 1, cost_usd: 0 } })),
  );
  await ask(page, "How long do returns take?");
  await expect(page.getByText("Answered by the backup model. Check it against the sources.")).toBeVisible();
});
