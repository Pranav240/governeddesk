import type { AskResult } from "@/lib/api";
import { Ban, CheckCircle2 } from "lucide-react";

const pill = "inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold text-heading";

// Small pill: answered from policy, or not in policy.
export function ResultTag({ result }: { result: AskResult }) {
  return result.refused ? (
    <span className={`${pill} border border-dashed border-foreground/60 bg-card`}>
      <Ban className="size-3.5" aria-hidden /> Not in Policy
    </span>
  ) : (
    <span className={`${pill} bg-accent ring-1 ring-sage/50`}>
      <CheckCircle2 className="size-3.5 text-primary" aria-hidden /> Answered from policy
    </span>
  );
}
