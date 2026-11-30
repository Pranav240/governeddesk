"use client";

import { apiPost, type AskResult } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { useState } from "react";

const REASONS: Record<string, string> = {
  weak_match: "No document matched closely enough.",
  not_in_sources: "The closest documents don't contain the answer.",
  bad_citations: "The answer could not be tied to a source, so it was withheld.",
  model_declined: "The model declined to answer.",
  model_output_incomplete: "The answer was cut off, so it was withheld.",
  model_unavailable: "No answer model is reachable right now. Try again later.",
};

export function AskForm({ companyId }: { companyId: string }) {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const onSubmit = async (e: React.SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    const q = question.trim();
    if (q.length < 3) return setError("Type a question first.");
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await apiPost<AskResult>("/ask", { company_id: companyId, question: q }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    }
    setBusy(false);
  };

  const cited = new Set(result?.citations ?? []);

  return (
    <div className="flex flex-col gap-6">
      <form onSubmit={onSubmit} className="flex flex-col gap-3">
        <Label htmlFor="question">Question</Label>
        <textarea
          id="question"
          rows={3}
          maxLength={1000}
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="How many days does a customer have to return an item?"
          className="w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
        />
        {error && <p className="text-sm text-red-500">{error}</p>}
        <Button type="submit" disabled={busy} className="w-fit">
          {busy ? "Thinking..." : "Ask"}
        </Button>
      </form>

      {result && (
        <section className="flex flex-col gap-4">
          <div className={`rounded-md border p-4 ${result.refused ? "border-amber-500/50" : ""}`}>
            <p className="whitespace-pre-wrap">{result.answer}</p>
            {result.refused && result.reason && (
              <p className="mt-2 text-sm text-muted-foreground">{REASONS[result.reason] ?? result.reason}</p>
            )}
            {result.usage?.fallback && (
              <p className="mt-2 text-sm text-amber-600">
                Answered by the backup model ({result.usage.model}). Check it against the sources.
              </p>
            )}
            <p className="mt-3 text-xs text-muted-foreground">
              {result.usage && `${result.usage.model} · `}
              {result.latency_ms} ms
              {result.usage && ` · ${result.usage.input_tokens + result.usage.output_tokens} tokens · $${result.usage.cost_usd.toFixed(5)}`}
              {result.top_similarity !== null && ` · best match ${result.top_similarity.toFixed(2)}`}
            </p>
          </div>

          {!result.refused && result.sources.length > 0 && (
            <div className="flex flex-col gap-2">
              <h2 className="text-sm font-semibold">Sources</h2>
              {result.sources
                .filter((s) => cited.has(s.n))
                .map((s) => (
                  <details key={s.n} className="rounded-md border p-3 text-sm">
                    <summary className="cursor-pointer">
                      [{s.n}] {s.title ?? "Untitled"}
                      {s.page ? `, page ${s.page}` : ""}{" "}
                      <span className="text-xs text-muted-foreground">(match {s.similarity.toFixed(2)})</span>
                    </summary>
                    <p className="mt-2 whitespace-pre-wrap text-muted-foreground">{s.content}</p>
                  </details>
                ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
