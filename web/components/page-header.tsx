import type { LucideIcon } from "lucide-react";

// Page title in a soft rounded banner, with decorative circles and a pill-shaped tag.
export function PageHeader({
  icon: Icon,
  tag,
  title,
  children,
}: {
  icon: LucideIcon;
  tag: string;
  title: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <header className="relative overflow-hidden rounded-4xl bg-card px-7 py-8 shadow-[0_8px_30px_-12px_rgba(15,23,42,0.12)] ring-1 ring-border/70 sm:px-10">
      <span aria-hidden className="absolute -right-10 -top-14 size-48 rounded-full bg-accent" />
      <span aria-hidden className="absolute right-24 top-10 size-10 rounded-full border-4 border-sage/30" />
      <span aria-hidden className="absolute -bottom-8 right-6 h-16 w-36 rotate-[-12deg] rounded-full bg-secondary" />
      <div className="relative flex items-start gap-5">
        <span className="grid size-14 shrink-0 place-items-center rounded-[1.4rem] bg-primary text-primary-foreground shadow-lg shadow-primary/20">
          <Icon className="size-7" aria-hidden />
        </span>
        <div className="flex min-w-0 flex-col gap-2">
          <span className="w-fit rounded-full bg-secondary px-3 py-0.5 text-xs font-semibold uppercase tracking-wider text-foreground">
            {tag}
          </span>
          <h1 className="text-3xl font-semibold">{title}</h1>
          {children && <div className="max-w-2xl text-sm leading-relaxed text-muted-foreground">{children}</div>}
        </div>
      </div>
    </header>
  );
}

// A white rounded compartment with a numbered or iconed circle in its header.
export function Panel({
  title,
  marker,
  aside,
  children,
}: {
  title: string;
  marker?: React.ReactNode;
  aside?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="flex flex-col gap-5 rounded-4xl bg-card p-6 shadow-[0_8px_30px_-12px_rgba(15,23,42,0.10)] ring-1 ring-border/70 sm:p-8">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          {marker != null && (
            <span className="grid size-9 place-items-center rounded-full bg-accent text-sm font-bold text-heading ring-1 ring-sage/40">
              {marker}
            </span>
          )}
          <h2 className="text-xl font-semibold">{title}</h2>
        </div>
        {aside}
      </div>
      {children}
    </section>
  );
}

// Small tip box beside the main panel: circle icon, short text.
export function Tip({ icon: Icon, title, children }: { icon: LucideIcon; title: string; children: React.ReactNode }) {
  return (
    <div className="flex gap-3 rounded-3xl bg-card p-5 ring-1 ring-border/70">
      <span className="grid size-9 shrink-0 place-items-center rounded-full bg-accent text-primary ring-1 ring-sage/40">
        <Icon className="size-4" aria-hidden />
      </span>
      <div className="flex flex-col gap-1 text-sm">
        <p className="font-semibold text-heading">{title}</p>
        <div className="leading-relaxed text-muted-foreground">{children}</div>
      </div>
    </div>
  );
}

export function Loading() {
  return (
    <div className="flex items-center gap-3 rounded-full bg-card px-5 py-3 text-sm ring-1 ring-border w-fit">
      <span className="size-2.5 animate-pulse rounded-full bg-sage" aria-hidden />
      Loading...
    </div>
  );
}
