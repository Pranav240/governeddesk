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
