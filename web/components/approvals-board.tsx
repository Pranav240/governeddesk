"use client";

import { apiPost, type AssistRow } from "@/lib/api";
import { useRequests } from "@/lib/use-requests";
import { RequestCard } from "@/components/request-card";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { useState } from "react";

const BOX =
  "w-full rounded-md border border-input bg-transparent px-3 py-2 text-xs shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";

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

  if (done) return <p className="text-sm">Sent: {done}. The Ops agent is resuming the run.</p>;

  return (
    <div className="flex flex-col gap-2">
      {editing && (
        <>
          <Label htmlFor={`args-${row.id}`}>Arguments (the action itself cannot change)</Label>
          <textarea id={`args-${row.id}`} rows={6} value={argsText} onChange={(e) => setArgsText(e.target.value)} className={BOX} />
          <Label htmlFor={`reply-${row.id}`}>
            Reply to the customer (the draft was written for the old arguments: make it match)
          </Label>
          <textarea id={`reply-${row.id}`} rows={5} maxLength={4000} value={replyText} onChange={(e) => setReplyText(e.target.value)} className={BOX} />
        </>
      )}
      <Label htmlFor={`note-${row.id}`}>Note (optional, kept with the decision)</Label>
      <textarea id={`note-${row.id}`} rows={2} maxLength={1000} value={note} onChange={(e) => setNote(e.target.value)} className={BOX} />
      {error && <p className="text-sm text-red-500">{error}</p>}
      <div className="flex gap-2">
        {editing ? (
          <>
            <Button size="sm" disabled={busy} onClick={() => send("edit")}>Send edited action</Button>
            <Button size="sm" variant="outline" disabled={busy} onClick={() => setEditing(false)}>Cancel edit</Button>
          </>
        ) : (
          <>
            <Button size="sm" disabled={busy} onClick={() => send("approve")}>Approve</Button>
            {row.ops?.proposed_action?.action && (
              <Button size="sm" variant="outline" disabled={busy} onClick={() => setEditing(true)}>Edit</Button>
            )}
            <Button size="sm" variant="destructive" disabled={busy} onClick={() => send("reject")}>Reject</Button>
          </>
        )}
      </div>
    </div>
  );
}

export function ApprovalsBoard({ companyId, canDecide }: { companyId: string; canDecide: boolean }) {
  const { rows, error } = useRequests(companyId, ["ops_paused"]);
  return (
    <section className="flex flex-col gap-3">
      {error && <p className="text-sm text-red-500">{error}</p>}
      {rows.length === 0 && <p className="text-sm text-muted-foreground">Nothing is waiting for approval.</p>}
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
