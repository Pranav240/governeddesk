import { createClient } from "@/lib/supabase/client";

// FastAPI service (api/). Not a secret; defaults to the local dev server.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function accessToken(): Promise<string> {
  const { data } = await createClient().auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new Error("You are signed out. Log in again.");
  return token;
}

async function send(path: string, body: unknown, extra: RequestInit = {}): Promise<Response> {
  const token = await accessToken();
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      ...extra,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new Error(`Cannot reach the API at ${API_URL}. Is it running?`);
  }
  if (!res.ok) {
    const detail = await res.json().then((j) => j.detail).catch(() => null);
    throw new Error(typeof detail === "string" ? detail : `API error ${res.status}`);
  }
  return res;
}

// POST to the API as the signed-in user. The API checks the token and runs queries under RLS.
export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return (await send(path, body)).json() as Promise<T>;
}

// GET from the API as the signed-in user (upgrade phase 6: transcripts).
export async function apiGet<T>(path: string, params: Record<string, string>): Promise<T> {
  const token = await accessToken();
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}?${new URLSearchParams(params)}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
  } catch {
    throw new Error(`Cannot reach the API at ${API_URL}. Is it running?`);
  }
  if (!res.ok) {
    const detail = await res.json().then((j) => j.detail).catch(() => null);
    throw new Error(typeof detail === "string" ? detail : `API error ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export type Transcript = {
  question: string;
  answer: string | null;
  status: string;
  reason: string | null;
  sources: { n: number; title: string | null; page: number | null }[];
  created_at: string;
};
export type TranscriptList = { configured: boolean; enabled: boolean; items: Transcript[] };

export type StreamEvent =
  | { event: "meta"; data: { sources: Source[]; retrieval: string } }
  | { event: "token"; data: { text: string } }
  | { event: "done"; data: AskResult };

// POST and read Server-Sent Events (upgrade phase 2, /ask/stream). Resolves with the `done` result.
// Text from `token` events is unverified until `done` says "verified" or "retracted".
export async function apiStream(
  path: string,
  body: unknown,
  onEvent: (e: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<AskResult> {
  const res = await send(path, body, { signal });
  if (!res.body) throw new Error("The API sent no answer stream.");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buf = "";
  let result: AskResult | null = null;
  for (;;) {
    let chunk: ReadableStreamReadResult<string>;
    try {
      chunk = await reader.read();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") throw err;
      throw new Error("The answer stream broke off. Try again.");
    }
    if (chunk.done) break;
    buf += chunk.value.replace(/\r\n/g, "\n");
    let end: number;
    while ((end = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, end);
      buf = buf.slice(end + 2);
      let event = "message";
      const data: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
      }
      if (!data.length) continue;
      const e = { event, data: JSON.parse(data.join("\n")) } as StreamEvent;
      if (e.event === "done") result = e.data;
      onEvent(e);
    }
  }
  if (!result) throw new Error("The answer stream stopped before it finished. Try again.");
  return result;
}

export type Source = {
  n: number;
  document_id: string;
  title: string | null;
  page: number | null;
  similarity: number;
  content: string;
};

export type AskResult = {
  refused: boolean;
  reason: string | null;
  answer: string;
  sources: Source[];
  citations: number[];
  top_similarity: number | null;
  usage: {
    model: string;
    fallback: boolean;
    input_tokens: number;
    output_tokens: number;
    cost_usd: number;
  } | null;
  retrieval?: "vector" | "hybrid" | "rerank" | "vector_fallback" | "hybrid_fallback";
  latency_ms: number;
  // /ask/stream only: verified = passed the citation check; retracted = text was shown, then failed
  // a check and was replaced by the refusal; refused = refused before any text was shown.
  status?: "verified" | "retracted" | "refused";
};

// Week 6: a stored assistant request (table assist_requests; users can only read it).
export type ProposedAction = { action: string | null; args: Record<string, unknown> | null; reply: string };

export type AssistRow = {
  id: string;
  company_id: string;
  created_by: string | null;
  text: string;
  customer_email: string | null;
  route: "answer" | "ops" | "human";
  status: string;
  answer: string | null;
  citations: { id: number; title: string | null }[];
  ops_summary: string | null;
  reason: string | null;
  ops_run_id: string | null;
  ops: {
    proposed_action: ProposedAction | null;
    reason_for_pause: string | null;
    critic_notes: unknown;
    reply_text: string | null;
    executed: boolean | null;
    decided_by: string | null;
    error: string | null;
    cost_usd?: number | null;
  } | null;
  cost_usd: number | null;
  created_at: string;
  updated_at: string;
};

export const STATUS_TEXT: Record<string, string> = {
  answered: "Answered",
  refused: "Not in the documents",
  needs_human: "Needs a person",
  blocked: "Blocked by the guardrail, needs a person",
  ops_needs_email: "Needs the customer's email to send to Ops",
  ops_not_linked: "This company is not linked to the Ops agent",
  ops_send_failed: "Could not reach the Ops agent",
  ops_queued: "Sent to Ops, queued",
  ops_running: "Ops agent working",
  ops_paused: "Waiting for approval",
  ops_committed: "Done by the Ops agent",
  ops_rejected: "Rejected, nothing done",
  ops_failed: "Ops agent failed",
};
