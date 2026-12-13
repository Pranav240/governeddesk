import { expect, test, type Page, type Route } from "@playwright/test";
import http from "node:http";
import { FAKE_API } from "../playwright.config";
import { readRun } from "./run-env";

// Chat (Ask) page. The API is mocked; each test checks what the page sends and what it shows.
// Since upgrade phase 2 the page reads Server-Sent Events from /ask/stream.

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
  status: "verified",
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
  status: "refused",
};

type Sent = { url: string; auth: string | undefined; body: unknown };

// Mock POST {FAKE_API}/ask; returns the list of ask requests the page sent.
// The Ask page also loads saved transcripts (upgrade phase 6, GET /transcripts): answered here as
// "not set up" and not counted, so these tests still see every ask request and only those.
async function mockAsk(page: Page, reply: (route: Route) => Promise<void>, transcripts: unknown = NO_TRANSCRIPTS) {
  const sent: Sent[] = [];
  await page.route(`${FAKE_API}/**`, async (route) => {
    const req = route.request();
    if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    if (new URL(req.url()).pathname.startsWith("/transcripts")) return json(route, transcripts);
    sent.push({ url: req.url(), auth: req.headers()["authorization"], body: req.postDataJSON() });
    await reply(route);
  });
  return sent;
}
const NO_TRANSCRIPTS = { configured: false, enabled: false, items: [] };
const cors = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "authorization, content-type",
  "access-control-allow-methods": "GET, POST, OPTIONS",
};
const json = (route: Route, body: unknown, status = 200) =>
  route.fulfill({ status, headers: cors, contentType: "application/json", body: JSON.stringify(body) });

const ev = (event: string, data: unknown) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
// The stream /ask/stream sends: meta, the text in pieces (unless refused before any text), done.
function sseBody(result: Record<string, unknown>, text?: string, withDone = true) {
  let body = ev("meta", { sources: result.sources ?? [], retrieval: "vector" });
  const draft = text ?? (result.refused ? "" : (result.answer as string));
  for (let i = 0; i < draft.length; i += 6) body += ev("token", { text: draft.slice(i, i + 6) });
  return withDone ? body + ev("done", result) : body;
}
const sse = (route: Route, result: Record<string, unknown>, text?: string, withDone = true) =>
  route.fulfill({ status: 200, headers: cors, contentType: "text/event-stream", body: sseBody(result, text, withDone) });

async function ask(page: Page, q: string) {
  await page.getByLabel("Question").fill(q);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
}

test.beforeEach(async ({ page }) => {
  await page.goto("/ask");
  await expect(page.getByRole("heading", { level: 1 })).toContainText(readRun().companyName);
});

test("answered: sends company id, question and token; shows answer and only cited sources", async ({ page }) => {
  const sent = await mockAsk(page, (r) => sse(r, answered()));
  await ask(page, "  How long do returns take?  ");

  await expect(page.getByText("Customers have 30 days to return an item [1].")).toBeVisible();
  await expect(page.getByText("Answered from policy")).toBeVisible();
  await expect(page.getByText("Verified", { exact: true })).toBeVisible();
  await expect(page.getByText("Returns policy, page 2")).toBeVisible();
  await expect(page.getByText("match 0.71")).toBeVisible();
  await expect(page.getByText("Shipping policy")).toHaveCount(0); // retrieved but not cited

  expect(sent).toHaveLength(1);
  expect(sent[0].url).toBe(`${FAKE_API}/ask/stream`);
  expect(sent[0].body).toEqual({ company_id: readRun().companyId, question: "How long do returns take?" });
  expect(sent[0].auth).toMatch(/^Bearer ey/);
});

test("refused: shows Not in Policy with the reason and no sources", async ({ page }) => {
  await mockAsk(page, (r) => sse(r, refused));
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
  const sent = await mockAsk(page, (r) => sse(r, answered()));
  await ask(page, " a ");
  await expect(page.getByText("Type a question first.")).toBeVisible();
  expect(sent).toHaveLength(0);
});

test("busy: button says Thinking and is disabled until the answer comes", async ({ page }) => {
  let release!: () => void;
  const gate = new Promise<void>((res) => (release = res));
  await mockAsk(page, async (r) => {
    await gate;
    await sse(r, answered());
  });
  await ask(page, "How long do returns take?");
  const busy = page.getByRole("button", { name: "Thinking..." });
  await expect(busy).toBeDisabled();
  await expect(page.getByText("Searching your documents...")).toBeVisible();
  release();
  await expect(page.getByRole("button", { name: "Ask", exact: true })).toBeEnabled();
  await expect(page.getByText("Answered from policy")).toBeVisible();
});

test("history: kept after reload, newest first, older ones under Earlier", async ({ page }) => {
  let n = 0;
  await mockAsk(page, (r) => (++n === 1 ? sse(r, refused) : sse(r, answered())));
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
    sse(r, answered({ usage: { model: "vertex_ai/gemini", fallback: true, input_tokens: 1, output_tokens: 1, cost_usd: 0 } })),
  );
  await ask(page, "How long do returns take?");
  await expect(page.getByText("Answered by the backup model. Check it against the sources.")).toBeVisible();
});

test("retracted: draft text is replaced by the refusal and marked Retracted", async ({ page }) => {
  const result = { ...refused, reason: "bad_citations", status: "retracted" };
  await mockAsk(page, (r) => sse(r, result, "Returns take 30 days [9]."));
  await ask(page, "How long do returns take?");
  await expect(page.getByText("Retracted", { exact: true })).toBeVisible();
  await expect(page.getByText("The answer could not be tied to a source, so it was withheld.")).toBeVisible();
  await expect(page.getByText("Returns take 30 days [9].")).toHaveCount(0);
  await page.reload(); // history keeps the final (retracted) result, not the draft
  await expect(page.getByText("Retracted", { exact: true })).toBeVisible();
  await expect(page.getByText("Returns take 30 days [9].")).toHaveCount(0);
});

test("stream breaks off: error shown, nothing kept", async ({ page }) => {
  await mockAsk(page, (r) => sse(r, answered(), undefined, false));
  await ask(page, "How long do returns take?");
  await expect(page.getByText("The answer stream stopped before it finished. Try again.")).toBeVisible();
  await page.reload();
  await expect(page.getByText("You asked:")).toHaveCount(0);
});

test("live: text shows as Unverified while it streams, then Verified", async ({ page }) => {
  // A real slow server on the fake API port (no page.route here), so the page sees a partial stream.
  let release!: () => void;
  const gate = new Promise<void>((res) => (release = res));
  const server = http.createServer(async (req, res) => {
    if (req.method === "OPTIONS") {
      res.writeHead(204, cors).end();
      return;
    }
    if (req.url?.startsWith("/transcripts")) {
      res.writeHead(200, { ...cors, "content-type": "application/json" }).end(JSON.stringify(NO_TRANSCRIPTS));
      return;
    }
    res.writeHead(200, { ...cors, "content-type": "text/event-stream", "cache-control": "no-cache" });
    res.write(ev("meta", { sources: SOURCES, retrieval: "vector" }));
    res.write(ev("token", { text: "Customers have " }));
    await gate;
    res.write(ev("token", { text: "30 days to return an item [1]." }));
    res.end(ev("done", answered()));
  });
  await new Promise<void>((res) => server.listen(Number(new URL(FAKE_API).port), "127.0.0.1", res));
  try {
    await ask(page, "How long do returns take?");
    await expect(page.getByTestId("live-text")).toContainText("Customers have");
    await expect(page.getByText("Unverified", { exact: true })).toBeVisible();
    await expect(page.getByText("Verified", { exact: true })).toHaveCount(0);
    release();
    await expect(page.getByText("Verified", { exact: true })).toBeVisible();
    await expect(page.getByText("Unverified", { exact: true })).toHaveCount(0);
    await expect(page.getByText("Customers have 30 days to return an item [1].")).toBeVisible();
  } finally {
    release();
    server.closeAllConnections();
    await new Promise((res) => server.close(res));
  }
});

test("saved transcripts: shown when the company opted in, and Clear mine sends a clear", async ({ page }) => {
  const run = readRun();
  const list = {
    configured: true,
    enabled: true,
    items: [{ question: "Saved question?", answer: "Saved answer [1].", status: "verified", reason: null,
      sources: [{ n: 1, title: "Returns policy", page: 2 }], created_at: "2026-12-13T10:00:00+00:00" }],
  };
  let cleared: unknown = null;
  await page.route(`${FAKE_API}/**`, async (route) => {
    const req = route.request();
    if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    const path = new URL(req.url()).pathname;
    if (path === "/transcripts") {
      expect(new URL(req.url()).searchParams.get("company_id")).toBe(run.companyId);
      return json(route, list);
    }
    if (path === "/transcripts/clear") {
      cleared = req.postDataJSON();
      return json(route, { deleted: 1 });
    }
    return route.fulfill({ status: 404, headers: cors });
  });
  await page.goto("/ask");
  const panel = page.getByRole("region", { name: "Saved transcripts" });
  await expect(panel.getByText("Saved question?")).toBeVisible();
  await expect(panel.getByText("Saved answer [1].")).toBeVisible();
  await panel.getByRole("button", { name: "Clear mine" }).click();
  await expect(panel.getByText("None yet.")).toBeVisible();
  expect(cleared).toEqual({ company_id: run.companyId });
});

test("saved transcripts: nothing shown when the company has not opted in", async ({ page }) => {
  await mockAsk(page, (r) => json(r, {}));
  await page.goto("/ask");
  await expect(page.getByRole("heading", { name: /Ask .* policies/ })).toBeVisible();
  await expect(page.getByRole("region", { name: "Saved transcripts" })).toHaveCount(0);
});
