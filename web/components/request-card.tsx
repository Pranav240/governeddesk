"use client";

import { apiPost, type AssistRow } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/notice";
import { StatusBadge, statusTone } from "@/components/status-badge";
import { cn } from "@/lib/utils";
import { CheckCircle2, Clock, PauseCircle, RefreshCw, Wrench } from "lucide-react";
import { useState } from "react";

const WAITING = new Set(["ops_queued", "ops_running", "ops_send_failed"]);

// The Ops critic's check of the draft, in words: {"ok":true,"issues":[]} -> "no issues found".
export function criticText(notes: unknown): string {
  if (typeof notes === "string") return notes;
  if (notes && typeof notes === "object" && "issues" in notes) {
    const { ok, issues } = notes as { ok?: boolean; issues?: unknown };
    const list = Array.isArray(issues) ? issues.map((i) => (typeof i === "string" ? i : JSON.stringify(i))) : [];
    if (list.length) return list.join("; ");
    if (ok !== false) return "no issues found";
  }
  return JSON.stringify(notes);
}

// The reply is only a draft until the run finishes: say whether the customer got it.
export function replyLabel(status: string): string {
  if (status === "ops_committed") return "Reply sent to the customer:";
  if (status === "ops_paused") return "Draft reply (sent only if approved):";
  if (status === "ops_rejected" || status === "ops_failed") return "Draft reply (not sent):";
  return "Draft reply to the customer:";
}

// Card outline follows the status: sage ring when done, solid slate when waiting, dashed when stopped.
const CARD = {
  done: "ring-1 ring-sage/50",
  waiting: "border-2 border-foreground/70",
  stopped: "border-2 border-dashed border-foreground/40",
};

// One stored request: what staff asked, what the assistant did, and the Ops run if there is one.
export function RequestCard({ row, children }: { row: AssistRow; children?: React.ReactNode }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const action = row.ops?.proposed_action;

  const refresh = async () => {
    setBusy(true);
    setError(null);
    try {
      await apiPost(`/requests/${row.id}/refresh`); // the change arrives through Realtime
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not check the status.");
    }
    setBusy(false);
  };

  return (
    <article className={cn("flex flex-col gap-3 rounded-3xl bg-card p-5 text-sm", CARD[statusTone(row.status)])}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="min-w-0 flex-1 whitespace-pre-wrap font-semibold text-heading">{row.text}</p>
        <StatusBadge status={row.status} />
      </div>
      {row.customer_email && (
        <p className="w-fit rounded-full bg-secondary px-3 py-0.5 text-xs">Customer: {row.customer_email}</p>
      )}

      {row.answer && <p className="whitespace-pre-wrap rounded-2xl bg-accent/60 px-4 py-3 leading-relaxed text-heading">{row.answer}</p>}
      {row.citations?.length > 0 && (
        <p className="text-xs text-muted-foreground">
          Sources: {row.citations.map((c) => `[${c.id}] ${c.title ?? "Untitled"}`).join(", ")}
        </p>
      )}
      {row.status === "refused" && (
        <p className="text-muted-foreground">The documents do not clearly answer this, so no answer was given.</p>
      )}
      {row.ops_summary && <p className="text-muted-foreground">For Ops: {row.ops_summary}</p>}
      {row.reason && row.route !== "answer" && <p className="text-muted-foreground">Why: {row.reason}</p>}

      {action && (
        <div className="flex flex-col gap-2 rounded-3xl bg-background p-4 ring-1 ring-border/70">
          <p className="flex items-center gap-2">
            <span className="grid size-7 place-items-center rounded-full bg-card ring-1 ring-border">
              <Wrench className="size-3.5 text-primary" aria-hidden />
            </span>
            <span className="font-semibold text-heading">Proposed action:</span> {action.action ?? "none (reply only)"}
          </p>
          {action.args && (
            <pre className="whitespace-pre-wrap break-all rounded-2xl bg-card px-4 py-3 text-xs ring-1 ring-border/70">{JSON.stringify(action.args, null, 2)}</pre>
          )}
          {row.ops?.reason_for_pause && (
            <p className="flex items-start gap-2 rounded-2xl border-2 border-foreground/70 bg-card px-3 py-2 text-heading">
              <PauseCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span><span className="font-semibold">Needs Approval:</span> {row.ops.reason_for_pause}</span>
            </p>
          )}
          {row.ops?.critic_notes != null && (
            <p className="text-xs text-muted-foreground">
              Critic: {criticText(row.ops.critic_notes)}
            </p>
          )}
          {row.ops?.reply_text && (
            <p className="whitespace-pre-wrap">
              <span className="font-semibold text-heading">{replyLabel(row.status)}</span> {row.ops.reply_text}
            </p>
          )}
          {row.ops?.executed && (
            <p className="flex items-center gap-2 font-semibold text-heading">
              <CheckCircle2 className="size-4 text-primary" aria-hidden /> Action executed.
            </p>
          )}
          {row.ops?.error && <Notice tone="error">Ops error: {row.ops.error}</Notice>}
        </div>
      )}

      {children}

      <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <Clock className="size-3.5" aria-hidden />
          {new Date(row.created_at).toLocaleString()}
        </span>
        {row.ops_run_id && WAITING.has(row.status) && (
          <Button variant="outline" size="sm" onClick={refresh} disabled={busy}>
            <RefreshCw aria-hidden />
            {busy ? "Checking..." : "Check status"}
          </Button>
        )}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
    </article>
  );
}
