"use client";

import { apiPost, type AssistRow } from "@/lib/api";
import { useRequests } from "@/lib/use-requests";
import { RequestCard } from "@/components/request-card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useState } from "react";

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
    <div className="flex flex-col gap-6">
      <form onSubmit={onSubmit} className="flex flex-col gap-3">
        <Label htmlFor="text">Request</Label>
        <textarea
          id="text"
          rows={3}
          maxLength={4000}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Customer says order ORD-1011 arrived broken and wants a refund."
          className="w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
        />
        <Label htmlFor="email">Customer email (needed when the request is an action on their order)</Label>
        <Input id="email" type="email" maxLength={320} value={email} onChange={(e) => setEmail(e.target.value)} />
        {error && <p className="text-sm text-red-500">{error}</p>}
        <Button type="submit" disabled={busy} className="w-fit">
          {busy ? "Working..." : "Send"}
        </Button>
      </form>

      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-semibold">Recent requests</h2>
        {loadError && <p className="text-sm text-red-500">{loadError}</p>}
        {rows.length === 0 && <p className="text-sm text-muted-foreground">None yet.</p>}
        {rows.map((r) => (
          <RequestCard key={r.id} row={r} />
        ))}
      </section>
    </div>
  );
}
