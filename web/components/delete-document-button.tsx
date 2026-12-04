"use client";

import { createClient } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";
import { Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

const BUCKET = "policy-docs";

// Row first, then file. If the row delete is refused, the file stays untouched.
// If the file delete then fails, we say so (an orphan file is hidden, not shown as broken).
export function DeleteDocumentButton({
  id,
  title,
  storagePath,
}: {
  id: string;
  title: string;
  storagePath: string;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  const onDelete = async () => {
    if (!window.confirm(`Delete "${title}"? This cannot be undone.`)) return;
    setBusy(true);
    setError(null);
    const supabase = createClient();

    const del = await supabase.from("documents").delete().eq("id", id).select("id");
    if (del.error || (del.data?.length ?? 0) === 0) {
      setBusy(false);
      return setError(del.error?.message ?? "Not allowed, or already deleted.");
    }

    const rm = await supabase.storage.from(BUCKET).remove([storagePath]);
    if (rm.error || (rm.data?.length ?? 0) === 0) {
      // alert, not setError: this row disappears on refresh, so inline text would vanish.
      window.alert(`Document deleted, but its file was not removed${rm.error ? `: ${rm.error.message}` : "."}`);
    }
    setBusy(false);
    router.refresh();
  };

  return (
    <div className="flex flex-col items-end gap-1">
      <Button variant="destructive" size="sm" onClick={onDelete} disabled={busy}>
        <Trash2 aria-hidden />
        {busy ? "Deleting..." : "Delete"}
      </Button>
      {error && <p className="max-w-60 text-right text-xs font-semibold text-heading">Problem: {error}</p>}
    </div>
  );
}
