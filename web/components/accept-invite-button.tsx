"use client";

import { createClient } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/notice";
import { useRouter } from "next/navigation";
import { useState } from "react";

// accept_invite in the database checks the invite is for this user's confirmed email, unused and unexpired.
export function AcceptInviteButton({ id, companyName }: { id: string; companyName: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();

  const accept = async () => {
    setBusy(true);
    setError(null);
    const { error } = await createClient().rpc("accept_invite", { invite_id: id });
    if (error) {
      setError(error.message);
      setBusy(false);
      return;
    }
    router.push("/documents");
    router.refresh();
  };

  return (
    <div className="flex flex-col gap-2">
      <Button type="button" onClick={accept} disabled={busy} className="w-fit" aria-label={`Join ${companyName}`}>
        {busy ? "Joining..." : "Join"}
      </Button>
      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}
