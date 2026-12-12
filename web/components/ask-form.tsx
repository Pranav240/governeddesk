"use client";

import { apiStream } from "@/lib/api";
import { loadAskHistory, saveAskHistory, type AskEntry } from "@/lib/ask-history";
import { Panel, Tip } from "@/components/page-header";
import { AnswerView } from "@/components/ask/answer-view";
import { HistoryList } from "@/components/ask/history-list";
import { QuestionForm } from "@/components/ask/question-form";
import { ResultTag } from "@/components/ask/result-tag";
import { LiveAnswer } from "@/components/ask/live-answer";
import { BookCheck, ShieldQuestion } from "lucide-react";
import { useEffect, useRef, useState } from "react";

// Ask page: question box, the answer as it streams (unverified), then the checked answer, and older
// answers from this tab. Only finished answers are kept; a stream that breaks off keeps nothing.
export function AskForm({ companyId, userId }: { companyId: string; userId: string }) {
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState<AskEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState<{ question: string; text: string } | null>(null);
  const abort = useRef<AbortController | null>(null);

  // After mount only: sessionStorage does not exist on the server.
  useEffect(() => setHistory(loadAskHistory(userId, companyId)), [userId, companyId]);
  // Leaving the page closes the stream, so the API stops the model.
  useEffect(() => () => abort.current?.abort(), []);

  const onSubmit = async (e: React.SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    const q = question.trim();
    if (q.length < 3) return setError("Type a question first.");
    setBusy(true);
    setError(null);
    const ctrl = new AbortController();
    abort.current = ctrl;
    setLive({ question: q, text: "" });
    try {
      const result = await apiStream(
        "/ask/stream",
        { company_id: companyId, question: q },
        (ev) => {
          if (ev.event === "token") setLive((l) => (l ? { ...l, text: l.text + ev.data.text } : l));
        },
        ctrl.signal,
      );
      const next = [{ question: q, result, at: Date.now() }, ...history];
      setHistory(next);
      saveAskHistory(userId, companyId, next);
    } catch (err) {
      if (!(err instanceof DOMException && err.name === "AbortError"))
        setError(err instanceof Error ? err.message : "Something went wrong.");
    }
    setLive(null);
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

      {live ? (
        <Panel title="Answer" marker={2}>
          <LiveAnswer question={live.question} text={live.text} />
        </Panel>
      ) : (
        latest && (
          <Panel title="Answer" marker={2} aside={<ResultTag result={latest.result} />}>
            <AnswerView entry={latest} />
          </Panel>
        )
      )}

      <HistoryList entries={live ? history : earlier} />
    </>
  );
}
