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
// The API refuses an approval when another request on the same order already ran (week 12 pilot:
// one order was approved twice). Its message starts with this; the approver may still go ahead.
const DUPLICATE_PREFIX = "Another request for";

// Approve, edit or reject a paused run. The reply box is always open when there is an action: an
// approver who only rewrites the reply sends an edit with the arguments unchanged, so the fix is kept
// as preference data (chosen = their reply, rejected = the draft). Reply-only proposals cannot be
// edited (the API refuses), so they get no reply box.
function DecisionForm({ row }: { row: AssistRow }) {
  const args = row.ops?.proposed_action?.args ?? {};
  const hasAction = Boolean(row.ops?.proposed_action?.action);
  const draft = row.ops?.reply_text ?? row.ops?.proposed_action?.reply ?? "";
  const [editing, setEditing] = useState(false);
  const [argsText, setArgsText] = useState(JSON.stringify(args, null, 2));
  const [replyText, setReplyText] = useState(draft);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [duplicate, setDuplicate] = useState(false);

  const replyChanged = hasAction && replyText.trim() !== draft.trim();

  const send = async (choice: "approve" | "reject", confirmDuplicate = false) => {
    // Approving with changed arguments or a changed reply is an edit.
    const decision = choice === "approve" && (editing || replyChanged) ? "edit" : choice;
    let edited: Record<string, unknown> | null = null;
    if (decision === "edit") {
      if (editing) {
        try {
          edited = JSON.parse(argsText);
        } catch {
          return setError("The edited arguments are not valid JSON.");
        }
        if (!edited || typeof edited !== "object" || Array.isArray(edited)) {
          return setError("The edited arguments must be a JSON object.");
        }
      } else {
        edited = args;
      }
      if (!replyText.trim()) return setError("Write the reply the customer will get.");
    }
    setBusy(true);
    setError(null);
    setDuplicate(false);
    try {
      await apiPost(`/requests/${row.id}/decision`, {
        decision,
        edited_args: edited,
        edited_reply: decision === "edit" ? replyText.trim() : null,
        note: note.trim() || null,
        confirm_duplicate: confirmDuplicate,
      });
      setDone(decision);
    } catch (err) {
      const message = err instanceof Error ? err.message : "The decision was not sent.";
      setError(message);
      setDuplicate(choice === "approve" && message.startsWith(DUPLICATE_PREFIX));
    }
    setBusy(false);
  };

  if (done) return <Notice tone="success">Sent: {done === "edit" ? "approved with your changes" : done}. The Ops agent is resuming the run.</Notice>;

  return (
    <div className="flex flex-col gap-3 rounded-3xl bg-secondary/60 p-4">
      {editing && (
        <>
          <Label htmlFor={`args-${row.id}`}>Arguments (the action itself cannot change)</Label>
          <Textarea id={`args-${row.id}`} rows={6} value={argsText} onChange={(e) => setArgsText(e.target.value)} className={BOX} />
        </>
      )}
      {hasAction && (
        <>
          <Label htmlFor={`reply-${row.id}`}>
            {editing
              ? "Reply to the customer (the draft was written for the old arguments: make it match)"
              : "Reply to the customer (change it if it is wrong, unclear or the wrong tone)"}
          </Label>
          <Textarea id={`reply-${row.id}`} rows={5} maxLength={4000} value={replyText} onChange={(e) => setReplyText(e.target.value)} className={BOX} />
        </>
      )}
      <Label htmlFor={`note-${row.id}`}>Note (optional, kept with the decision)</Label>
      <Textarea id={`note-${row.id}`} rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} className={BOX} />
      {error && <Notice tone="error">{error}</Notice>}
      {duplicate && (
        <Button size="sm" variant="outline" className="w-fit" disabled={busy} onClick={() => send("approve", true)}>
          Approve anyway (I checked the order)
        </Button>
      )}
      <div className="flex flex-wrap gap-2">
        {editing ? (
          <>
            <Button size="sm" disabled={busy} onClick={() => send("approve")}>
              <Check aria-hidden />
              Send edited action
            </Button>
            <Button size="sm" variant="outline" disabled={busy} onClick={() => setEditing(false)}>Cancel edit</Button>
          </>
        ) : (
          <>
            <Button size="sm" disabled={busy} onClick={() => send("approve")}>
              <Check aria-hidden />
              {replyChanged ? "Approve with my reply" : "Approve"}
            </Button>
            {hasAction && (
              <Button size="sm" variant="outline" disabled={busy} onClick={() => setEditing(true)}>
                <PenLine aria-hidden />
                Edit amount or details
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
