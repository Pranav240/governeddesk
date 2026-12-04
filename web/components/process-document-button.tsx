"use client";

import { apiPost } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

// Runs ingestion (extract, chunk, embed) for one document through the API.
export function ProcessDocumentButton({ id, label = "Process" }: { id: string; label?: string }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  const onClick = async () => {
    setBusy(true);
    setError(null);
    try {
      await apiPost(`/ingest/${id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Processing failed.");
    }
    setBusy(false);
    router.refresh();
  };

  return (
    <div className="flex flex-col items-end gap-1">
      <Button variant="secondary" size="sm" onClick={onClick} disabled={busy}>
        <RefreshCw aria-hidden className={busy ? "animate-spin" : ""} />
        {busy ? "Processing..." : label}
      </Button>
      {error && <p className="max-w-60 text-right text-xs font-semibold text-heading">Problem: {error}</p>}
    </div>
  );
}
