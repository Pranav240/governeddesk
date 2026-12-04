import { redirect } from "next/navigation";
import { Suspense } from "react";
import { Check, ClipboardCheck, PenLine, X } from "lucide-react";
import { getMyCompany } from "@/lib/company";
import { ApprovalsBoard } from "@/components/approvals-board";
import { Loading, PageHeader } from "@/components/page-header";

const CHOICES = [
  { icon: Check, title: "Approve", text: "Sends the action as proposed." },
  { icon: PenLine, title: "Edit", text: "Changes the arguments, not the action." },
  { icon: X, title: "Reject", text: "Stops the run. No reply is sent." },
];

async function Approvals() {
  const { company } = await getMyCompany();
  if (!company) redirect("/onboarding");
  // Only a hint for the page: the API checks the role again on every decision.
  const canDecide = company.role === "admin" || company.role === "approver";

  return (
    <>
      <PageHeader icon={ClipboardCheck} tag="Human approval" title="Approvals">
        Actions the Ops agent paused for a person. Every decision is kept.
      </PageHeader>
      <div className="grid gap-4 sm:grid-cols-3">
        {CHOICES.map(({ icon: Icon, title, text }) => (
          <div key={title} className="flex items-center gap-3 rounded-full bg-card py-2 pl-2 pr-5 ring-1 ring-border/70">
            <span className="grid size-10 shrink-0 place-items-center rounded-full bg-accent ring-1 ring-sage/40">
              <Icon className="size-4 text-primary" aria-hidden />
            </span>
            <span className="text-xs leading-snug">
              <span className="block font-semibold text-heading">{title}</span>
              {text}
            </span>
          </div>
        ))}
      </div>
      <ApprovalsBoard companyId={company.id} canDecide={canDecide} />
    </>
  );
}

export default function ApprovalsPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Approvals />
    </Suspense>
  );
}
