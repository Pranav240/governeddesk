"use client";

import { createClient } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/notice";
import { Store } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

// Week 11: join the shared demo company as an approver (join_demo_company in the database checks
// that it is a demo and that the user has no other company).
export function JoinDemoButton({ demoId }: { demoId: string }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  const join = async () => {
    setBusy(true);
    setError(null);
    const { error } = await createClient().rpc("join_demo_company", { cid: demoId });
    if (error) {
      setError(error.message);
      setBusy(false);
      return;
    }
    router.push("/assist");
    router.refresh();
  };

  return (
    <div className="flex flex-col gap-4">
      {error && <Notice tone="error">{error}</Notice>}
      <Button type="button" onClick={join} disabled={busy} className="w-fit">
        <Store aria-hidden />
        {busy ? "Joining..." : "Join the demo shop"}
      </Button>
    </div>
  );
}
