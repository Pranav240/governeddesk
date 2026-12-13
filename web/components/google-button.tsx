"use client";

import { createClient } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/notice";
import { useState } from "react";

// Upgrade phase 4: Google sign-in through Supabase. Google sends the user back to Supabase, which
// sends them to /auth/callback with a one-time code. New Google users get no company until invited.
export function GoogleButton() {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const signIn = async () => {
    setBusy(true);
    setError(null);
    const { error } = await createClient().auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${window.location.origin}/auth/callback?next=/documents` },
    });
    // On success the browser leaves this page, so only errors come back here.
    if (error) {
      setError(error.message);
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <Button type="button" variant="outline" className="w-full" onClick={signIn} disabled={busy}>
        {busy ? "Opening Google..." : "Continue with Google"}
      </Button>
      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}
