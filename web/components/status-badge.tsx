import { STATUS_TEXT } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Ban, CheckCircle2, Hourglass } from "lucide-react";

const DONE = new Set(["answered", "ops_committed", "ready"]);
const STOPPED = new Set(["refused", "ops_rejected", "ops_failed", "ops_send_failed", "ops_not_linked", "failed"]);

export type StatusTone = "done" | "waiting" | "stopped";

export function statusTone(status: string): StatusTone {
  if (DONE.has(status)) return "done";
  if (STOPPED.has(status)) return "stopped";
  return "waiting";
}

const DOC_TEXT: Record<string, string> = {
  ready: "Ready",
  processing: "Processing",
  uploaded: "Not processed",
  failed: "Processing failed",
};

// Done: filled sage pill. Waiting: solid slate outline. Stopped: dashed slate outline. Always icon + words.
export function StatusBadge({ status, kind = "request" }: { status: string; kind?: "request" | "document" }) {
  const tone = statusTone(status);
  const Icon = tone === "done" ? CheckCircle2 : tone === "stopped" ? Ban : Hourglass;
  const text = (kind === "document" ? DOC_TEXT[status] : STATUS_TEXT[status]) ?? status;
  return (
    <span
      className={cn(
        "inline-flex h-fit shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold text-heading",
        tone === "done" && "bg-accent ring-1 ring-sage/50",
        tone === "waiting" && "border-2 border-foreground/80 bg-card",
        tone === "stopped" && "border border-dashed border-foreground/60 bg-card",
      )}
    >
      <Icon className={cn("size-3.5", tone === "done" && "text-primary")} aria-hidden />
      {text}
    </span>
  );
}
