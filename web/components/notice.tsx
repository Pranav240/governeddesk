import { cn } from "@/lib/utils";
import { AlertCircle, CheckCircle2, Info } from "lucide-react";

// Messages use shape, icon and words, not red/amber/green: the palette has three hues only.
const TONES = {
  error: { icon: AlertCircle, label: "Problem", box: "border-2 border-foreground/70 bg-card" },
  success: { icon: CheckCircle2, label: "Done", box: "border border-sage/40 bg-accent" },
  info: { icon: Info, label: "Note", box: "border border-dashed border-foreground/40 bg-card" },
} as const;

export function Notice({
  tone = "info",
  children,
  className,
}: {
  tone?: keyof typeof TONES;
  children: React.ReactNode;
  className?: string;
}) {
  const t = TONES[tone];
  const Icon = t.icon;
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={cn("flex items-start gap-3 rounded-3xl px-4 py-3 text-sm text-heading", t.box, className)}
    >
      <span
        className={cn(
          "mt-0.5 grid size-6 shrink-0 place-items-center rounded-full",
          tone === "success" ? "bg-primary text-primary-foreground" : "bg-heading text-white",
        )}
      >
        <Icon className="size-4" aria-hidden />
      </span>
      <p className="min-w-0 break-words">
        <span className="font-semibold">{t.label}: </span>
        {children}
      </p>
    </div>
  );
}
