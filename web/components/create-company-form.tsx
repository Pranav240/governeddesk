"use client";

import { createClient } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Notice } from "@/components/notice";
import { useRouter } from "next/navigation";
import { useState } from "react";

export function CreateCompanyForm() {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  const onSubmit = async (e: React.SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    const trimmed = name.trim();
    if (trimmed.length < 2 || trimmed.length > 80) {
      setError("Company name must be 2 to 80 characters.");
      return;
    }
    setBusy(true);
    setError(null);

    // The only way to create a company: the RPC also makes the caller its admin.
    const { error } = await createClient().rpc("create_company", {
      company_name: trimmed,
    });

    if (error) {
      setError(error.message);
      setBusy(false);
      return;
    }
    router.push("/documents");
    router.refresh();
  };

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4">
      <div className="grid gap-2">
        <Label htmlFor="company-name">Company name</Label>
        <Input
          id="company-name"
          required
          minLength={2}
          maxLength={80}
          placeholder="Acme Support"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      <Button type="submit" disabled={busy}>
        {busy ? "Creating..." : "Create company"}
      </Button>
    </form>
  );
}
