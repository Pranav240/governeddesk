"use client";

import { apiGet, apiPost, type Transcript, type TranscriptList } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { useCallback, useEffect, useState } from "react";

// Upgrade phase 6: the signed-in user's own saved transcripts (only when their company opted in).
export function TranscriptsList({ companyId }: { companyId: string }) {
  const [items, setItems] = useState<Transcript[] | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    apiGet<TranscriptList>("/transcripts", { company_id: companyId, limit: "20" })
      .then((r) => {
        setEnabled(r.configured && r.enabled);
        setItems(r.items);
      })
      // Own short message: the Ask form already shows the API's error, so do not repeat it here.
      .catch(() => setError("Saved transcripts could not be loaded."));
  }, [companyId]);

  useEffect(load, [load]);

  const clear = async () => {
    setBusy(true);
    setError(null);
    try {
      await apiPost("/transcripts/clear", { company_id: companyId });
      setItems([]);
    } catch {
      setError("Could not clear your saved transcripts.");
    } finally {
      setBusy(false);
    }
  };

  if (error) return <p className="text-xs text-muted-foreground">{error}</p>;
  if (!items || (!enabled && items.length === 0)) return null;
  return (
    <section aria-label="Saved transcripts" className="flex flex-col gap-3 rounded-4xl bg-card p-6 ring-1 ring-border/70">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">Your saved transcripts</h2>
        <div className="flex items-center gap-2">
          <Button type="button" variant="outline" size="sm" onClick={load}>Refresh</Button>
          {items.length > 0 && (
            <Button type="button" variant="outline" size="sm" onClick={clear} disabled={busy}>
              {busy ? "Clearing..." : "Clear mine"}
            </Button>
          )}
        </div>
      </div>
      <p className="text-xs text-muted-foreground">Only you see these. Kept 30 days. Your admin turned this on.</p>
      {items.length === 0 && <p className="text-sm text-muted-foreground">None yet.</p>}
      <ul className="flex flex-col gap-2">
        {items.map((t) => (
          <li key={t.created_at + t.question} className="rounded-3xl bg-background px-4 py-3 ring-1 ring-border/70">
            <p className="text-sm font-semibold text-heading">{t.question}</p>
            <p className="text-sm">{t.answer ?? `Not answered (${t.reason ?? t.status})`}</p>
            <p className="text-xs text-muted-foreground">
              {new Date(t.created_at).toLocaleString()} · {t.status}
              {t.sources.length > 0 && ` · ${t.sources.map((s) => s.title).filter(Boolean).join(", ")}`}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
