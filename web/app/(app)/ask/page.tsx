import { redirect } from "next/navigation";
import { Suspense } from "react";
import { MessageCircleQuestion } from "lucide-react";
import { getMyCompany } from "@/lib/company";
import { AskForm } from "@/components/ask-form";
import { TranscriptsList } from "@/components/transcripts-list";
import { Loading, PageHeader } from "@/components/page-header";

async function Ask() {
  const { company, userId } = await getMyCompany();
  if (!company) redirect("/onboarding");

  return (
    <>
      <PageHeader icon={MessageCircleQuestion} tag="Ask" title={<>Ask {company.name}&apos;s policies</>}>
        Answers come only from your company&apos;s processed documents, with sources. If nothing matches
        well, you get &quot;I can&apos;t answer&quot; instead of a guess.
      </PageHeader>
      <AskForm companyId={company.id} userId={userId} />
      <TranscriptsList companyId={company.id} />
    </>
  );
}

export default function AskPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Ask />
    </Suspense>
  );
}
