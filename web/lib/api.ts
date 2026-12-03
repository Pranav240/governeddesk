import { createClient } from "@/lib/supabase/client";

// FastAPI service (api/). Not a secret; defaults to the local dev server.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// POST to the API as the signed-in user. The API checks the token and runs queries under RLS.
export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const { data } = await createClient().auth.getSession();
  const token = data.session?.access_token;
  if (!token) throw new Error("You are signed out. Log in again.");

  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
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
