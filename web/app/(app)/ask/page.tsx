import { redirect } from "next/navigation";
import { Suspense } from "react";
import { getMyCompany } from "@/lib/company";
import { AskForm } from "@/components/ask-form";

async function Ask() {
  const { company } = await getMyCompany();
  if (!company) redirect("/onboarding");

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold">Ask {company.name}&apos;s policies</h1>
        <p className="text-sm text-muted-foreground">
          Answers come only from your company&apos;s processed documents, with sources. If nothing
          matches well, you get &quot;I can&apos;t answer&quot; instead of a guess.
        </p>
      </div>
      <AskForm companyId={company.id} />
    </div>
  );
}

export default function AskPage() {
  return (
    <Suspense fallback={<p className="text-sm">Loading...</p>}>
      <Ask />
    </Suspense>
  );
}
