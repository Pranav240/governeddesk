import { Brand } from "@/components/brand";

// Shared backdrop for login, sign-up and password pages: green canvas, soft circles and a pill, brand on top.
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative min-h-svh overflow-hidden">
      <span aria-hidden className="pointer-events-none absolute -left-24 -top-24 size-96 rounded-full bg-white/10" />
      <span aria-hidden className="pointer-events-none absolute -bottom-32 -right-20 size-[28rem] rounded-full bg-black/10" />
      <span aria-hidden className="pointer-events-none absolute right-[12%] top-[18%] size-16 rounded-full border-[6px] border-white/20" />
      <span aria-hidden className="pointer-events-none absolute bottom-[14%] left-[10%] h-10 w-40 -rotate-12 rounded-full bg-sage/40" />
      <div className="absolute left-6 top-6 z-10">
        <Brand onCanvas />
      </div>
      <div className="relative">{children}</div>
    </div>
  );
}
