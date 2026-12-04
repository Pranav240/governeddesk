import Link from "next/link";

// Logo: a sage circle holding a smaller white circle, next to the name.
export function Brand({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="flex items-center gap-2.5">
      <span aria-hidden className="relative grid size-9 place-items-center rounded-full bg-primary">
        <span className="size-3.5 rounded-full bg-white" />
        <span className="absolute -right-0.5 -top-0.5 size-3 rounded-full bg-sage ring-2 ring-background" />
      </span>
      <span className="font-display text-xl font-semibold tracking-tight text-heading">GovernedDesk</span>
    </Link>
  );
}
