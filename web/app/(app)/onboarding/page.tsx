import { redirect } from "next/navigation";
import { Suspense } from "react";
import { getMyCompany } from "@/lib/company";
import { CreateCompanyForm } from "@/components/create-company-form";

async function Onboarding() {
  const { company } = await getMyCompany();
  if (company) redirect("/documents");

  return (
    <div className="max-w-md flex flex-col gap-4">
      <h1 className="text-2xl font-bold">Create your company</h1>
      <p className="text-sm text-muted-foreground">
        You are not in a company yet. Create one to start uploading policy
        documents. You will be its admin.
      </p>
      <CreateCompanyForm />
    </div>
  );
}

export default function OnboardingPage() {
  return (
    <Suspense fallback={<p className="text-sm">Loading...</p>}>
      <Onboarding />
    </Suspense>
  );
}
