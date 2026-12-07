"use client";

import { apiPost, type AskResult } from "@/lib/api";
import { loadAskHistory, saveAskHistory, type AskEntry } from "@/lib/ask-history";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Notice } from "@/components/notice";
import { Panel, Tip } from "@/components/page-header";
import { Ban, BookCheck, CheckCircle2, History, Quote, Send, ShieldQuestion } from "lucide-react";
import { useEffect, useState } from "react";

const REASONS: Record<string, string> = {
  weak_match: "No document matched closely enough.",
  not_in_sources: "The closest documents don't contain the answer.",
  bad_citations: "The answer could not be tied to a source, so it was withheld.",
  model_declined: "The model declined to answer.",
  model_output_incomplete: "The answer was cut off, so it was withheld.",
  model_unavailable: "No answer model is reachable right now. Try again later.",
};

export function AskForm({ companyId, userId }: { companyId: string; userId: string }) {
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<AskEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // After mount only: sessionStorage does not exist on the server.
  useEffect(() => setHistory(loadAskHistory(userId, companyId)), [userId, companyId]);

  const onSubmit = async (e: React.SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    const q = question.trim();
    if (q.length < 3) return setError("Type a question first.");
    setBusy(true);
    setError(null);
    try {
      const result = await apiPost<AskResult>("/ask", { company_id: companyId, question: q });
      const next = [{ question: q, result, at: Date.now() }, ...history];
      setHistory(next);
      saveAskHistory(userId, companyId, next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    }
    setBusy(false);
  };

  const [latest, ...earlier] = history;

  return (
    <>
      <div className="grid gap-8 lg:grid-cols-[1.6fr_1fr]">
        <Panel title="Your question" marker={1}>
          <form onSubmit={onSubmit} className="flex flex-col gap-4">
            <Label htmlFor="question" className="sr-only">
              Question
            </Label>
            <Textarea
              id="question"
              rows={4}
              maxLength={1000}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="How many days does a customer have to return an item?"
            />
            {error && <Notice tone="error">{error}</Notice>}
            <Button type="submit" disabled={busy} className="w-fit">
              <Send aria-hidden />
              {busy ? "Thinking..." : "Ask"}
            </Button>
          </form>
        </Panel>
        <div className="flex flex-col gap-4">
          <Tip icon={BookCheck} title="Cited, or nothing">
            Every answer points to the policy lines it used. Open a source to check it.
          </Tip>
          <Tip icon={ShieldQuestion} title="Weak matches are refused">
            If your documents don&apos;t cover it, you get a clear &quot;not in policy&quot;, not a guess.
          </Tip>
        </div>
      </div>

      {latest && (
        <Panel title="Answer" marker={2} aside={<ResultTag result={latest.result} />}>
          <AnswerView entry={latest} />
        </Panel>
      )}

      {earlier.length > 0 && (
        <Panel title="Earlier in this tab" marker={<History className="size-4" aria-hidden />}>
          <p className="-mt-2 text-sm text-muted-foreground">
            Kept only in this browser tab. Cleared when you close the tab or log out.
          </p>
          <div className="flex flex-col gap-3">
            {earlier.map((entry) => (
              <details
                key={entry.at}
                className="rounded-3xl bg-background px-5 py-3 text-sm ring-1 ring-border/70 open:ring-sage/40"
              >
                <summary className="flex cursor-pointer list-none items-center gap-3">
                  <span className="font-semibold text-heading">{entry.question}</span>
                  <span className="ml-auto shrink-0">
                    <ResultTag result={entry.result} />
                  </span>
                </summary>
                <div className="mt-3 flex flex-col gap-4 border-t border-border pt-3">
                  <AnswerView entry={entry} hideQuestion />
                </div>
              </details>
            ))}
          </div>
        </Panel>
      )}
    </>
  );
}

function ResultTag({ result }: { result: AskResult }) {
  return result.refused ? (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-dashed border-foreground/60 bg-card px-3 py-1 text-xs font-semibold text-heading">
      <Ban className="size-3.5" aria-hidden /> Not in Policy
    </span>
  ) : (
    <span className="inline-flex items-center gap-1.5 rounded-full bg-accent px-3 py-1 text-xs font-semibold text-heading ring-1 ring-sage/50">
      <CheckCircle2 className="size-3.5 text-primary" aria-hidden /> Answered from policy
    </span>
  );
}

function AnswerView({ entry, hideQuestion }: { entry: AskEntry; hideQuestion?: boolean }) {
  const { question, result } = entry;
  const cited = new Set(result.citations ?? []);
  const sources = !result.refused ? (result.sources ?? []).filter((s) => cited.has(s.n)) : [];

  return (
    <>
      {!hideQuestion && (
        <p className="text-sm text-muted-foreground">
          <span className="font-semibold text-heading">You asked:</span> {question}
        </p>
      )}
      <div
        className={
          result.refused
            ? "rounded-3xl border-2 border-dashed border-foreground/40 bg-background p-6"
            : "relative rounded-3xl bg-accent/60 p-6 pl-14 ring-1 ring-sage/30"
        }
      >
        {!result.refused && <Quote aria-hidden className="absolute left-5 top-6 size-5 text-primary" />}
        <p className="whitespace-pre-wrap leading-relaxed text-heading">{result.answer}</p>
        {result.refused && result.reason && (
          <p className="mt-3 text-sm text-muted-foreground">{REASONS[result.reason] ?? result.reason}</p>
        )}
      </div>
      {result.usage?.fallback && <Notice>Answered by the backup model. Check it against the sources.</Notice>}

      {sources.length > 0 && (
        <div className="flex flex-col gap-3">
          <h3 className="text-base font-semibold">Sources</h3>
          {sources.map((s) => (
            <details
              key={s.n}
              className="group rounded-3xl bg-background px-5 py-3 text-sm ring-1 ring-border/70 open:ring-sage/40"
            >
              <summary className="flex cursor-pointer list-none items-center gap-3">
                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-primary text-xs font-bold text-primary-foreground">
                  {s.n}
                </span>
                <span className="font-semibold text-heading">
                  {s.title ?? "Untitled"}
                  {s.page ? `, page ${s.page}` : ""}
                </span>
                <span className="ml-auto rounded-full bg-secondary px-2.5 py-0.5 text-xs text-foreground">
                  match {s.similarity.toFixed(2)}
                </span>
              </summary>
              <p className="mt-3 whitespace-pre-wrap border-t border-border pt-3 leading-relaxed text-muted-foreground">
                {s.content}
              </p>
            </details>
          ))}
        </div>
      )}
    </>
  );
}
