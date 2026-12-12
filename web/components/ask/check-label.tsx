import type { AskResult } from "@/lib/api";
import { CircleDashed, ShieldCheck, Undo2 } from "lucide-react";

const pill = "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold";

// Where the answer stands against the source check (upgrade phase 2).
export function CheckLabel({ status }: { status: "unverified" | AskResult["status"] }) {
  if (status === "unverified")
    return (
      <span className={`${pill} bg-secondary text-foreground`} role="status">
        <CircleDashed className="size-3.5 animate-spin [animation-duration:3s]" aria-hidden /> Unverified
      </span>
    );
  if (status === "verified")
    return (
      <span className={`${pill} bg-primary/10 text-primary ring-1 ring-primary/30`}>
        <ShieldCheck className="size-3.5" aria-hidden /> Verified
      </span>
    );
  if (status === "retracted")
    return (
      <span className={`${pill} bg-destructive/10 text-destructive ring-1 ring-destructive/30`}>
        <Undo2 className="size-3.5" aria-hidden /> Retracted
      </span>
    );
  return null;
}
