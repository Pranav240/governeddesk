import { redirect } from "next/navigation";
import { Suspense } from "react";
import { Sparkles } from "lucide-react";
import { getMyCompany } from "@/lib/company";
import { AssistForm } from "@/components/assist-form";
import { Loading, PageHeader } from "@/components/page-header";

async function Assist() {
  const { company } = await getMyCompany();
  if (!company) redirect("/onboarding");

  return (
    <>
      <PageHeader icon={Sparkles} tag="Assistant" title="Handle a customer request">
        Paste a customer&apos;s request. Policy questions are answered from {company.name}&apos;s documents.
        Actions on an order go to the Ops agent, and risky ones wait for an approver. Complaints, threats
        and anything unusual go to a person.
      </PageHeader>
      <AssistForm companyId={company.id} isDemo={company.isDemo} />
    </>
  );
}

export default function AssistPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Assist />
    </Suspense>
  );
}
