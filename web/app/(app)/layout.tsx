import { AppNav } from "@/components/app-nav";
import { AuthButton } from "@/components/auth-button";
import { Brand } from "@/components/brand";
import { Suspense } from "react";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="relative min-h-screen overflow-x-hidden">
      <span aria-hidden className="pointer-events-none absolute -left-32 top-40 size-80 rounded-full bg-accent/70 blur-3xl" />
      <span aria-hidden className="pointer-events-none absolute -right-24 top-[28rem] size-72 rounded-full bg-secondary blur-3xl" />
      <div className="sticky top-0 z-20 px-4 pt-4">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 rounded-4xl bg-card/90 px-5 py-3 shadow-[0_8px_30px_-12px_rgba(15,23,42,0.15)] ring-1 ring-border/70 backdrop-blur">
          <Brand href="/documents" />
          <AppNav />
          <Suspense>
            <AuthButton />
          </Suspense>
        </div>
      </div>
      <div className="relative mx-auto flex w-full max-w-5xl flex-col gap-8 px-4 py-10">{children}</div>
    </main>
  );
}
