"use client";

import { apiPost, type AssistRow } from "@/lib/api";
import { useRequests } from "@/lib/use-requests";
import { RequestCard } from "@/components/request-card";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Notice } from "@/components/notice";
import { Check, ClipboardCheck, PenLine, X } from "lucide-react";
import { useState } from "react";

const BOX = "text-xs";

function DecisionForm({ row }: { row: AssistRow }) {
  const args = row.ops?.proposed_action?.args ?? {};
  const [editing, setEditing] = useState(false);
  const [argsText, setArgsText] = useState(JSON.stringify(args, null, 2));
  const [replyText, setReplyText] = useState(row.ops?.reply_text ?? row.ops?.proposed_action?.reply ?? "");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const send = async (decision: "approve" | "edit" | "reject") => {
    let edited: Record<string, unknown> | null = null;
    if (decision === "edit") {
      try {
        edited = JSON.parse(argsText);
      } catch {
        return setError("The edited arguments are not valid JSON.");
      }
      if (!edited || typeof edited !== "object" || Array.isArray(edited)) {
        return setError("The edited arguments must be a JSON object.");
      }
      if (!replyText.trim()) return setError("Write the reply the customer will get.");
    }
    setBusy(true);
    setError(null);
    try {
      await apiPost(`/requests/${row.id}/decision`, {
        decision,
        edited_args: edited,
        edited_reply: decision === "edit" ? replyText.trim() : null,
        note: note.trim() || null,
      });
      setDone(decision);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The decision was not sent.");
    }
    setBusy(false);
  };

  if (done) return <Notice tone="success">Sent: {done}. The Ops agent is resuming the run.</Notice>;

  return (
    <div className="flex flex-col gap-3 rounded-3xl bg-secondary/60 p-4">
      {editing && (
        <>
          <Label htmlFor={`args-${row.id}`}>Arguments (the action itself cannot change)</Label>
          <Textarea id={`args-${row.id}`} rows={6} value={argsText} onChange={(e) => setArgsText(e.target.value)} className={BOX} />
          <Label htmlFor={`reply-${row.id}`}>
            Reply to the customer (the draft was written for the old arguments: make it match)
          </Label>
          <Textarea id={`reply-${row.id}`} rows={5} maxLength={4000} value={replyText} onChange={(e) => setReplyText(e.target.value)} className={BOX} />
        </>
      )}
      <Label htmlFor={`note-${row.id}`}>Note (optional, kept with the decision)</Label>
      <Textarea id={`note-${row.id}`} rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} className={BOX} />
      {error && <Notice tone="error">{error}</Notice>}
      <div className="flex flex-wrap gap-2">
        {editing ? (
          <>
            <Button size="sm" disabled={busy} onClick={() => send("edit")}>
              <Check aria-hidden />
              Send edited action
            </Button>
            <Button size="sm" variant="outline" disabled={busy} onClick={() => setEditing(false)}>Cancel edit</Button>
          </>
        ) : (
          <>
            <Button size="sm" disabled={busy} onClick={() => send("approve")}>
              <Check aria-hidden />
              Approve
            </Button>
            {row.ops?.proposed_action?.action && (
              <Button size="sm" variant="outline" disabled={busy} onClick={() => setEditing(true)}>
                <PenLine aria-hidden />
                Edit
              </Button>
            )}
            <Button size="sm" variant="destructive" disabled={busy} onClick={() => send("reject")}>
              <X aria-hidden />
              Reject
            </Button>
          </>
        )}
      </div>
    </div>
  );
}

export function ApprovalsBoard({ companyId, canDecide }: { companyId: string; canDecide: boolean }) {
  const { rows, error } = useRequests(companyId, ["ops_paused"]);
  return (
    <section className="flex flex-col gap-4">
      {error && <Notice tone="error">{error}</Notice>}
      {rows.length === 0 && !error && (
        <div className="flex flex-col items-center gap-3 rounded-4xl border border-dashed border-foreground/30 bg-card px-6 py-12 text-center">
          <span className="grid size-16 place-items-center rounded-full bg-accent">
            <ClipboardCheck className="size-7 text-primary" aria-hidden />
          </span>
          <p className="font-display text-lg font-semibold text-heading">All clear</p>
          <p className="text-sm text-muted-foreground">Nothing is waiting for approval.</p>
        </div>
      )}
      {rows.map((r) => (
        <RequestCard key={r.id} row={r}>
          {canDecide ? (
            <DecisionForm row={r} />
          ) : (
            <p className="text-xs text-muted-foreground">Only admins and approvers can decide.</p>
          )}
        </RequestCard>
      ))}
    </section>
  );
}
