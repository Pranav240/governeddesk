"use client";

import { cn } from "@/lib/utils";
import { BookOpen, ClipboardCheck, MessageCircleQuestion, Sparkles } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/documents", label: "Documents", icon: BookOpen },
  { href: "/ask", label: "Ask", icon: MessageCircleQuestion },
  { href: "/assist", label: "Assistant", icon: Sparkles },
  { href: "/approvals", label: "Approvals", icon: ClipboardCheck },
];

// Pill tabs; the current page is a filled pill.
export function AppNav() {
  const path = usePathname();
  return (
    <nav aria-label="Main" className="flex flex-wrap items-center gap-1 rounded-full bg-secondary p-1">
      {LINKS.map(({ href, label, icon: Icon }) => {
        const active = path === href || path.startsWith(`${href}/`);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex items-center gap-2 rounded-full px-4 py-2 text-sm font-semibold transition-colors",
              active ? "bg-card text-heading shadow-sm ring-1 ring-sage/40" : "text-foreground hover:bg-card/70",
            )}
          >
            <Icon className={cn("size-4", active && "text-primary")} aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
