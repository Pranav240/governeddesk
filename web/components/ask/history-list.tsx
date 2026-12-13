import type { AskEntry } from "@/lib/ask-history";
import { Panel } from "@/components/page-header";
import { History } from "lucide-react";
import { AnswerView } from "./answer-view";
import { ResultTag } from "./result-tag";
import { foldCard } from "./source-list";

// Older answers from this browser tab, folded.
export function HistoryList({ entries }: { entries: AskEntry[] }) {
  if (entries.length === 0) return null;
  return (
    <Panel title="Earlier in this tab" marker={<History className="size-4" aria-hidden />}>
      <p className="-mt-2 text-sm text-muted-foreground">
        Kept only in this browser tab. Cleared when you close the tab or log out.
      </p>
      <div className="flex flex-col gap-3">
        {entries.map((entry) => (
          <details key={entry.at} className={foldCard}>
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
  );
}
