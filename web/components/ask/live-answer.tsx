import { CheckLabel } from "./check-label";

// The answer while it is still being written: shown as it arrives, not yet checked.
export function LiveAnswer({ question, text }: { question: string; text: string }) {
  return (
    <>
      <p className="text-sm text-muted-foreground">
        <span className="font-semibold text-heading">You asked:</span> {question}
      </p>
      <div className="rounded-3xl bg-background p-6 ring-1 ring-border/70" aria-live="polite" aria-busy="true">
        <div className="mb-3">
          <CheckLabel status="unverified" />
        </div>
        <p className="whitespace-pre-wrap leading-relaxed text-heading" data-testid="live-text">
          {text || <span className="text-muted-foreground">Searching your documents...</span>}
          {text && <span aria-hidden className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-primary align-middle" />}
        </p>
        <p className="mt-3 text-xs text-muted-foreground">
          Not checked yet. The citations are checked when the answer is complete.
        </p>
      </div>
    </>
  );
}
