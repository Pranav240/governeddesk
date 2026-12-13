"use client";

import { createClient } from "@/lib/supabase/client";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Notice } from "@/components/notice";
import { useRouter } from "next/navigation";
import { useState } from "react";

const ROLES = [
  { value: "agent", label: "Agent: reads, uploads, asks" },
  { value: "approver", label: "Approver: reads, approves actions" },
  { value: "admin", label: "Admin: everything, including invites" },
];

// Upgrade phase 4: admins invite people by email. create_invite in the database checks the admin role;
// the person accepts after signing in with that same email (Google or password).
export function InviteForm({ companyId }: { companyId: string }) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("agent");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const router = useRouter();

  const onSubmit = async (e: React.SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setSent(null);
    const trimmed = email.trim().toLowerCase();
    const { error } = await createClient().rpc("create_invite", {
      cid: companyId,
      invite_email: trimmed,
      invite_role: role,
    });
    setBusy(false);
    if (error) {
      setError(error.message);
      return;
    }
    setSent(trimmed);
    setEmail("");
    router.refresh();
  };

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4">
      <div className="grid gap-2">
        <Label htmlFor="invite-email">Email</Label>
        <Input
          id="invite-email"
          type="email"
          required
          maxLength={254}
          placeholder="teammate@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </div>
      <div className="grid gap-2">
        <Label htmlFor="invite-role">Role</Label>
        <select
          id="invite-role"
          value={role}
          onChange={(e) => setRole(e.target.value)}
          className="h-9 rounded-md border border-input bg-transparent px-3 text-sm shadow-sm"
        >
          {ROLES.map((r) => (
            <option key={r.value} value={r.value}>
              {r.label}
            </option>
          ))}
        </select>
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      {sent && (
        <Notice tone="success">
          Invite saved for {sent}. Tell them to sign in with that email; the invite is on their welcome page
          for 7 days. No email is sent.
        </Notice>
      )}
      <Button type="submit" disabled={busy} className="w-fit">
        {busy ? "Saving..." : "Invite"}
      </Button>
    </form>
  );
}
