"use client";

import { apiPost, type AssistRow } from "@/lib/api";
import { useRequests } from "@/lib/use-requests";
import { RequestCard } from "@/components/request-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Notice } from "@/components/notice";
import { Panel } from "@/components/page-header";
import { BookOpen, Inbox, Send, UserRound, Wrench } from "lucide-react";
import { useState } from "react";

const ROUTES = [
  { icon: BookOpen, title: "Answer", text: "Policy questions, answered with sources." },
  { icon: Wrench, title: "Ops action", text: "Order actions; risky ones need approval." },
  { icon: UserRound, title: "A person", text: "Complaints, threats, anything unusual." },
];

export function AssistForm({ companyId }: { companyId: string }) {
  const [text, setText] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { rows, error: loadError, setRows } = useRequests(companyId);

  const onSubmit = async (e: React.SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    const t = text.trim();
    if (t.length < 3) return setError("Type the request first.");
    setBusy(true);
    setError(null);
    try {
      const row = await apiPost<AssistRow>("/assist", {
        company_id: companyId,
        text: t,
        customer_email: email.trim() || null,
      });
      setRows((prev) => [row, ...prev.filter((r) => r.id !== row.id)]);
      setText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    }
    setBusy(false);
  };

  return (
    <>
      <div className="grid gap-4 sm:grid-cols-3">
        {ROUTES.map(({ icon: Icon, title, text }) => (
          <div key={title} className="flex items-center gap-3 rounded-full bg-card py-2 pl-2 pr-5 ring-1 ring-border/70">
            <span className="grid size-10 shrink-0 place-items-center rounded-full bg-accent ring-1 ring-sage/40">
              <Icon className="size-4 text-primary" aria-hidden />
            </span>
            <span className="text-xs leading-snug">
              <span className="block font-semibold text-heading">{title}</span>
              {text}
            </span>
          </div>
        ))}
      </div>

      <Panel title="New request" marker={1}>
        <form onSubmit={onSubmit} className="flex flex-col gap-4">
          <div className="flex flex-col gap-2">
            <Label htmlFor="text">What the customer wrote</Label>
            <Textarea
              id="text"
              rows={4}
              maxLength={4000}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Customer says order ORD-1011 arrived broken and wants a refund."
            />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor="email">Customer email</Label>
            <Input
              id="email"
              type="email"
              maxLength={320}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Needed when the request is an action on their order"
            />
          </div>
          {error && <Notice tone="error">{error}</Notice>}
          <Button type="submit" disabled={busy} className="w-fit">
            <Send aria-hidden />
            {busy ? "Working..." : "Send"}
          </Button>
        </form>
      </Panel>

      <Panel title="Recent requests" marker={2} aside={<span className="text-sm text-muted-foreground">{rows.length}</span>}>
        {loadError && <Notice tone="error">{loadError}</Notice>}
        {rows.length === 0 && !loadError && (
          <div className="flex flex-col items-center gap-3 rounded-3xl border border-dashed border-foreground/30 px-6 py-10 text-center">
            <span className="grid size-14 place-items-center rounded-full bg-accent">
              <Inbox className="size-6 text-primary" aria-hidden />
            </span>
            <p className="text-sm text-muted-foreground">None yet. Send a request above.</p>
          </div>
        )}
        <div className="flex flex-col gap-4">
          {rows.map((r) => (
            <RequestCard key={r.id} row={r} />
          ))}
        </div>
      </Panel>
    </>
  );
}
