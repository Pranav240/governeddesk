"use client";

import { apiPost, type AskResult } from "@/lib/api";
import { loadAskHistory, saveAskHistory, type AskEntry } from "@/lib/ask-history";
import { Panel, Tip } from "@/components/page-header";
import { AnswerView } from "@/components/ask/answer-view";
import { HistoryList } from "@/components/ask/history-list";
import { QuestionForm } from "@/components/ask/question-form";
import { ResultTag } from "@/components/ask/result-tag";
import { BookCheck, ShieldQuestion } from "lucide-react";
import { useEffect, useState } from "react";

// Ask page: question box, latest answer, older answers from this tab.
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
          <QuestionForm question={question} onChange={setQuestion} onSubmit={onSubmit} error={error} busy={busy} />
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

      <HistoryList entries={earlier} />
    </>
  );
}
