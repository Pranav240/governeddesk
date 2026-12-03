"use client";

import { apiPost, STATUS_TEXT, type AssistRow } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { useState } from "react";

const WAITING = new Set(["ops_queued", "ops_running", "ops_send_failed"]);

function tone(status: string) {
  if (status === "ops_paused" || status === "needs_human" || status === "blocked") return "border-amber-500/60";
  if (status === "ops_failed" || status === "ops_send_failed" || status === "ops_rejected") return "border-red-500/50";
  if (status === "ops_committed" || status === "answered") return "border-green-600/40";
  return "";
}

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
    <article className={`rounded-md border p-4 text-sm flex flex-col gap-2 ${tone(row.status)}`}>
      <div className="flex justify-between gap-3">
        <p className="font-medium whitespace-pre-wrap">{row.text}</p>
        <span className="shrink-0 text-xs rounded border px-2 py-0.5 h-fit">{STATUS_TEXT[row.status] ?? row.status}</span>
      </div>
      {row.customer_email && <p className="text-xs text-muted-foreground">Customer: {row.customer_email}</p>}

      {row.answer && <p className="whitespace-pre-wrap">{row.answer}</p>}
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
        <div className="rounded border p-3 flex flex-col gap-1">
          <p>
            <span className="font-semibold">Proposed action:</span> {action.action ?? "none (reply only)"}
          </p>
          {action.args && (
            <pre className="text-xs whitespace-pre-wrap break-all">{JSON.stringify(action.args, null, 2)}</pre>
          )}
          {row.ops?.reason_for_pause && <p className="text-amber-600">Paused because: {row.ops.reason_for_pause}</p>}
          {row.ops?.critic_notes != null && (
            <p className="text-xs text-muted-foreground">
              Critic: {typeof row.ops.critic_notes === "string" ? row.ops.critic_notes : JSON.stringify(row.ops.critic_notes)}
            </p>
          )}
          {row.ops?.reply_text && (
            <p className="whitespace-pre-wrap">
              <span className="font-semibold">Draft reply to the customer:</span> {row.ops.reply_text}
            </p>
          )}
          {row.ops?.executed && <p className="text-green-700">Action executed.</p>}
          {row.ops?.error && <p className="text-red-500">Ops error: {row.ops.error}</p>}
        </div>
      )}

      {children}

      <div className="flex items-center gap-3 text-xs text-muted-foreground">
        <span>{new Date(row.created_at).toLocaleString()}</span>
        {row.cost_usd != null && <span>assistant ${Number(row.cost_usd).toFixed(5)}</span>}
        {row.ops?.cost_usd != null && <span>Ops agent ${Number(row.ops.cost_usd).toFixed(5)}</span>}
        {row.ops_run_id && WAITING.has(row.status) && (
          <Button variant="outline" size="sm" onClick={refresh} disabled={busy}>
            {busy ? "Checking..." : "Check status"}
          </Button>
        )}
      </div>
      {error && <p className="text-sm text-red-500">{error}</p>}
    </article>
  );
}
