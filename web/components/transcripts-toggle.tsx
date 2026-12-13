"use client";

import { apiGet, apiPost, type TranscriptList } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/notice";
import { useEffect, useState } from "react";

// Upgrade phase 6: admins opt their company in or out of saved Ask transcripts (MongoDB, 30 days).
// Off by default, so the "questions are not stored" promise holds unless an admin turns this on.
export function TranscriptsToggle({ companyId }: { companyId: string }) {
  const [state, setState] = useState<{ configured: boolean; enabled: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiGet<TranscriptList>("/transcripts", { company_id: companyId, limit: "1" })
      .then((r) => setState({ configured: r.configured, enabled: r.enabled }))
      .catch((e) => setError(e instanceof Error ? e.message : "Could not load the setting."));
  }, [companyId]);

  const flip = async () => {
    if (!state) return;
    setBusy(true);
    setError(null);
    try {
      const r = await apiPost<{ enabled: boolean }>("/transcripts/settings", { company_id: companyId, enabled: !state.enabled });
      setState({ ...state, enabled: r.enabled });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not change the setting.");
    } finally {
      setBusy(false);
    }
  };

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!state) return <p className="text-sm text-muted-foreground">Loading...</p>;
  if (!state.configured) return <Notice>Transcripts are not set up on this server.</Notice>;
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm">
        Saved transcripts are <span className="font-semibold text-heading">{state.enabled ? "on" : "off"}</span>.
        When on, each Ask question and answer is stored for 30 days so the person who asked can see it later
        (only they can). Source titles are kept, not the policy text.
      </p>
      <Button type="button" variant="outline" onClick={flip} disabled={busy} className="w-fit">
        {busy ? "Saving..." : state.enabled ? "Turn transcripts off" : "Turn transcripts on"}
      </Button>
    </div>
  );
}
