"use client";

import { apiPost } from "@/lib/api";
import { Button } from "@/components/ui/button";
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
        {busy ? "Processing..." : label}
      </Button>
      {error && <p className="text-xs text-red-500 max-w-60 text-right">{error}</p>}
    </div>
  );
}
