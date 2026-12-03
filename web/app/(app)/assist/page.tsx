import { redirect } from "next/navigation";
import { Suspense } from "react";
import { getMyCompany } from "@/lib/company";
import { AssistForm } from "@/components/assist-form";

async function Assist() {
  const { company } = await getMyCompany();
  if (!company) redirect("/onboarding");

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold">Assistant</h1>
        <p className="text-sm text-muted-foreground">
          Paste a customer&apos;s request. Policy questions are answered from {company.name}&apos;s documents.
          Actions on an order go to the Ops agent, and risky ones wait for an approver. Complaints, threats
          and anything unusual go to a person.
        </p>
      </div>
      <AssistForm companyId={company.id} />
    </div>
  );
}

export default function AssistPage() {
  return (
    <Suspense fallback={<p className="text-sm">Loading...</p>}>
      <Assist />
    </Suspense>
  );
}
