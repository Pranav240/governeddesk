"use client";

import { createClient } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";
import { useRouter } from "next/navigation";
import { useState } from "react";

// RLS lets only admins of the invite's company delete it.
export function RevokeInviteButton({ id, email }: { id: string; email: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();

  const revoke = async () => {
    setBusy(true);
    setError(null);
    const { data, error } = await createClient().from("invites").delete().eq("id", id).select("id");
    setBusy(false);
    if (error || !data?.length) {
      setError(error?.message ?? "Could not revoke.");
      return;
    }
    router.refresh();
  };

  return (
    <span className="flex items-center gap-2">
      {error && <span className="text-xs text-destructive">{error}</span>}
      <Button type="button" variant="outline" size="sm" onClick={revoke} disabled={busy} aria-label={`Revoke invite for ${email}`}>
        {busy ? "Revoking..." : "Revoke"}
      </Button>
    </span>
  );
}
