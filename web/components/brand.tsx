import { cn } from "@/lib/utils";
import Link from "next/link";

// Logo: a sage circle holding a smaller white circle, next to the name.
export function Brand({ href = "/", onCanvas = false }: { href?: string; onCanvas?: boolean }) {
  return (
    <Link href={href} className="flex items-center gap-2.5">
      <span aria-hidden className={cn("relative grid size-9 place-items-center rounded-full", onCanvas ? "bg-white" : "bg-primary")}>
        <span className={cn("size-3.5 rounded-full", onCanvas ? "bg-primary" : "bg-white")} />
        <span className={cn("absolute -right-0.5 -top-0.5 size-3 rounded-full bg-sage ring-2", onCanvas ? "ring-canvas" : "ring-card")} />
      </span>
      <span className={cn("font-display text-xl font-semibold tracking-tight", onCanvas ? "text-white" : "text-heading")}>GovernedDesk</span>
    </Link>
  );
}
