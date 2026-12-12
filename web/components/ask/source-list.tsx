import type { Source } from "@/lib/api";

export const foldCard =
  "rounded-3xl bg-background px-5 py-3 text-sm ring-1 ring-border/70 open:ring-sage/40";

// The cited policy chunks, each folded; open one to read the exact text.
export function SourceList({ sources }: { sources: Source[] }) {
  if (sources.length === 0) return null;
  return (
    <div className="flex flex-col gap-3">
      <h3 className="text-base font-semibold">Sources</h3>
      {sources.map((s) => (
        <details key={s.n} className={`group ${foldCard}`}>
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
  );
}
