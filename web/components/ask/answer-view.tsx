import type { AskEntry } from "@/lib/ask-history";
import { Notice } from "@/components/notice";
import { Quote } from "lucide-react";
import { REASONS } from "./reasons";
import { SourceList } from "./source-list";
import { CheckLabel } from "./check-label";

// One question and its answer (or refusal), with only the sources the answer cites.
export function AnswerView({ entry, hideQuestion }: { entry: AskEntry; hideQuestion?: boolean }) {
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
        {(result.status === "verified" || result.status === "retracted") && (
          <div className="mb-3">
            <CheckLabel status={result.status} />
          </div>
        )}
        <p className="whitespace-pre-wrap leading-relaxed text-heading">{result.answer}</p>
        {result.refused && result.reason && (
          <p className="mt-3 text-sm text-muted-foreground">{REASONS[result.reason] ?? result.reason}</p>
        )}
        {result.status === "retracted" && (
          <p className="mt-2 text-xs text-muted-foreground">
            A draft was shown while it was written, then withdrawn because it failed this check.
          </p>
        )}
      </div>
      {result.usage?.fallback && <Notice>Answered by the backup model. Check it against the sources.</Notice>}
      <SourceList sources={sources} />
    </>
  );
}
