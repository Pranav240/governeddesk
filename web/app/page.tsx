import { AuthButton } from "@/components/auth-button";
import { Brand } from "@/components/brand";
import { Button } from "@/components/ui/button";
import {
  ArrowRight,
  BookCheck,
  Building2,
  ClipboardCheck,
  FileUp,
  Lock,
  MessageCircleQuestion,
  ShieldQuestion,
} from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";

const STEPS = [
  { icon: FileUp, title: "Upload policies", text: "Returns, shipping, leave: your own documents, private to your company." },
  { icon: MessageCircleQuestion, title: "Ask in plain words", text: "Answers quote the policy lines they used." },
  { icon: ClipboardCheck, title: "Approve risky actions", text: "Refunds and cancellations wait for a person." },
];

const FEATURES = [
  { icon: BookCheck, title: "Cited answers", text: "Every answer links to its sources, so staff can check it in one click." },
  { icon: ShieldQuestion, title: "Refuses weak matches", text: "If the policy doesn't cover it, you get \"not in policy\", not a guess." },
  { icon: Lock, title: "One company, one vault", text: "Row Level Security in the database keeps each company's data apart." },
  { icon: Building2, title: "Built for teams", text: "Admins, agents and approvers each get the actions their role allows." },
];

export default function Home() {
  return (
    <main className="relative min-h-screen overflow-hidden">
      <span aria-hidden className="pointer-events-none absolute -right-40 -top-40 size-[34rem] rounded-full bg-white/10" />
      <span aria-hidden className="pointer-events-none absolute -left-24 top-[30rem] size-80 rounded-full bg-black/10" />

      <div className="relative px-4 pt-4">
        <nav className="mx-auto flex max-w-6xl items-center justify-between gap-3 rounded-full bg-card/90 px-5 py-3 shadow-[0_8px_30px_-12px_rgba(15,23,42,0.15)] ring-1 ring-border/70 backdrop-blur">
          <Brand />
          <Suspense>
            <AuthButton />
          </Suspense>
        </nav>
      </div>

      <section className="relative mx-auto grid max-w-6xl items-center gap-12 px-6 py-20 lg:grid-cols-[1.2fr_1fr]">
        <div className="flex flex-col gap-6">
          <span className="w-fit rounded-full bg-card px-4 py-1.5 text-xs font-semibold uppercase tracking-wider text-heading ring-1 ring-sage/40">
            Support copilot with human approval
          </span>
          <h1 className="text-5xl font-semibold leading-[1.05] text-white sm:text-6xl">
            Answers your team can <span className="relative isolate whitespace-nowrap">trust<span aria-hidden className="absolute -bottom-1 left-0 -z-10 h-3 w-full -rotate-1 rounded-full bg-sage" /></span>.
          </h1>
          <p className="max-w-xl text-lg leading-relaxed text-white/90">
            GovernedDesk answers staff questions from your own policy documents, with sources. It refuses when
            the policy is silent, and risky actions wait for a person.
          </p>
          <div className="flex flex-wrap gap-3">
            <Button asChild size="lg" className="bg-white text-heading shadow-lg shadow-black/10 hover:bg-accent">
              <Link href="/auth/sign-up">
                Try the demo <ArrowRight aria-hidden />
              </Link>
            </Button>
            <Button asChild size="lg" variant="outline" className="border-white/70 bg-transparent text-white hover:bg-white/10 hover:text-white">
              <Link href="/auth/login">Sign in</Link>
            </Button>
          </div>
          <p className="text-sm text-white/80">Demo only: use made-up data. Usage is capped per day.</p>
        </div>

        {/* A sample answer, drawn with circles and pills */}
        <div aria-hidden className="relative">
          <span className="absolute -left-6 -top-6 size-20 rounded-full border-[6px] border-white/25" />
          <span className="absolute -bottom-5 -right-3 h-12 w-32 rotate-6 rounded-full bg-sage/50" />
          <div className="relative flex flex-col gap-4 rounded-4xl bg-card p-7 shadow-[0_20px_50px_-20px_rgba(15,23,42,0.25)] ring-1 ring-border/70">
            <div className="ml-auto w-fit max-w-[85%] rounded-3xl rounded-br-lg bg-secondary px-5 py-3 text-sm text-heading">
              How long does a customer have to return an item?
            </div>
            <div className="w-fit max-w-[90%] rounded-3xl rounded-bl-lg bg-accent px-5 py-3 text-sm text-heading ring-1 ring-sage/30">
              30 days from delivery, unused and in original packaging <span className="font-bold text-primary">[1]</span>.
            </div>
            <div className="flex flex-wrap gap-2">
              <span className="flex items-center gap-2 rounded-full bg-background px-3 py-1.5 text-xs ring-1 ring-border">
                <span className="grid size-5 place-items-center rounded-full bg-primary text-[10px] font-bold text-white">1</span>
                Returns policy
              </span>
              <span className="flex items-center gap-1.5 rounded-full bg-accent px-3 py-1.5 text-xs font-semibold text-heading ring-1 ring-sage/50">
                <BookCheck className="size-3.5 text-primary" /> Answered from policy
              </span>
            </div>
            <div className="flex items-center gap-3 rounded-full border-2 border-foreground/70 px-4 py-2 text-xs font-semibold text-heading">
              <ClipboardCheck className="size-4" /> Refund of $40: Needs Approval
            </div>
          </div>
        </div>
      </section>

      <section className="relative mx-auto max-w-6xl px-6 pb-16">
        <h2 className="mb-10 text-center text-3xl font-semibold text-white">How it works</h2>
        <ol className="grid gap-6 md:grid-cols-3">
          {STEPS.map(({ icon: Icon, title, text }, i) => (
            <li key={title} className="relative flex flex-col items-center gap-4 rounded-4xl bg-card px-6 pb-8 pt-10 text-center ring-1 ring-border/70">
              <span className="absolute -top-5 grid size-10 place-items-center rounded-full bg-heading font-display font-bold text-white ring-4 ring-canvas">
                {i + 1}
              </span>
              <span className="grid size-16 place-items-center rounded-full bg-accent ring-1 ring-sage/40">
                <Icon className="size-7 text-primary" aria-hidden />
              </span>
              <h3 className="text-lg font-semibold">{title}</h3>
              <p className="text-sm leading-relaxed text-muted-foreground">{text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="relative mx-auto max-w-6xl px-6 pb-20">
        <div className="grid gap-6 rounded-[2.5rem] bg-card p-8 ring-1 ring-border/70 sm:grid-cols-2 sm:p-12">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <div key={title} className="flex gap-4">
              <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-secondary">
                <Icon className="size-5 text-primary" aria-hidden />
              </span>
              <div className="flex flex-col gap-1">
                <h3 className="text-lg font-semibold">{title}</h3>
                <p className="text-sm leading-relaxed text-muted-foreground">{text}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <footer className="relative mx-auto mb-8 flex max-w-6xl flex-wrap items-center justify-between gap-3 rounded-full bg-card px-6 py-4 text-xs text-muted-foreground ring-1 ring-border/70">
        <span>GovernedDesk, a portfolio project by Pranav Thota.</span>
        <span className="rounded-full bg-secondary px-3 py-1">All demo data is synthetic</span>
      </footer>
    </main>
  );
}
