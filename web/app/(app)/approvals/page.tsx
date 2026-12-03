import { redirect } from "next/navigation";
import { Suspense } from "react";
import { getMyCompany } from "@/lib/company";
import { ApprovalsBoard } from "@/components/approvals-board";

async function Approvals() {
  const { company } = await getMyCompany();
  if (!company) redirect("/onboarding");
  // Only a hint for the page: the API checks the role again on every decision.
  const canDecide = company.role === "admin" || company.role === "approver";

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold">Approvals</h1>
        <p className="text-sm text-muted-foreground">
          Actions the Ops agent paused for a person. Approve sends them as proposed, Edit changes the
          arguments (not the action), Reject stops the run and no reply is sent. Every decision is kept.
        </p>
      </div>
      <ApprovalsBoard companyId={company.id} canDecide={canDecide} />
    </div>
  );
}

export default function ApprovalsPage() {
  return (
    <Suspense fallback={<p className="text-sm">Loading...</p>}>
      <Approvals />
    </Suspense>
  );
}
