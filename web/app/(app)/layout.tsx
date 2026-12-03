import { AuthButton } from "@/components/auth-button";
import { ThemeSwitcher } from "@/components/theme-switcher";
import Link from "next/link";
import { Suspense } from "react";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="min-h-screen flex flex-col items-center">
      <nav className="w-full flex justify-center border-b border-b-foreground/10 h-16">
        <div className="w-full max-w-4xl flex justify-between items-center p-3 px-5 text-sm">
          <div className="flex gap-5 items-center">
            <Link href="/documents" className="font-semibold">
              GovernedDesk
            </Link>
            <Link href="/documents" className="hover:underline">
              Documents
            </Link>
            <Link href="/ask" className="hover:underline">
              Ask
            </Link>
            <Link href="/assist" className="hover:underline">
              Assistant
            </Link>
            <Link href="/approvals" className="hover:underline">
              Approvals
            </Link>
          </div>
          <div className="flex items-center gap-4">
            <Suspense>
              <AuthButton />
            </Suspense>
            <ThemeSwitcher />
          </div>
        </div>
      </nav>
      <div className="w-full max-w-4xl flex-1 p-5">{children}</div>
    </main>
  );
}
