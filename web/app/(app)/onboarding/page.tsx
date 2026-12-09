import { redirect } from "next/navigation";
import { Suspense } from "react";
import { Building2, FileUp, MessageCircleQuestion, Store } from "lucide-react";
import { getMyCompany } from "@/lib/company";
import { CreateCompanyForm } from "@/components/create-company-form";
import { JoinDemoButton } from "@/components/join-demo-button";
import { Loading, PageHeader, Panel } from "@/components/page-header";

const NEXT = [
  { icon: Building2, text: "Create your company. You become its admin." },
  { icon: FileUp, text: "Upload one or two policy documents." },
  { icon: MessageCircleQuestion, text: "Ask questions and get answers with sources." },
];

async function Onboarding() {
  const { supabase, company } = await getMyCompany();
  if (company) redirect("/documents");
  const { data: demoId } = await supabase.rpc("demo_company_id");

  return (
    <>
      <PageHeader icon={Building2} tag="Welcome" title="Create your company">
        You are not in a company yet. Create one to start uploading policy documents.
      </PageHeader>
      {demoId && (
        <Panel title="Or try the demo shop" marker={<Store className="size-4" aria-hidden />}>
          <p className="-mt-2 text-sm text-muted-foreground">
            Join Brightcart, a made-up online shop, as an approver. Send customer requests to its Ops agent
            and approve, edit or reject the refunds it proposes. Your requests are visible only to you, but
            the shop is shared (an order someone else refunded stays refunded). Do not type personal information.
          </p>
          <JoinDemoButton demoId={demoId as string} />
        </Panel>
      )}
      <div className="grid gap-8 md:grid-cols-2">
        <Panel title="Company name" marker={1}>
          <CreateCompanyForm />
        </Panel>
        <ol className="flex flex-col gap-3">
          {NEXT.map(({ icon: Icon, text }, i) => (
            <li key={text} className="flex items-center gap-4 rounded-full bg-card py-2 pl-2 pr-6 ring-1 ring-border/70">
              <span className="grid size-11 shrink-0 place-items-center rounded-full bg-accent ring-1 ring-sage/40">
                <Icon className="size-5 text-primary" aria-hidden />
              </span>
              <span className="text-sm">
                <span className="font-semibold text-heading">Step {i + 1}. </span>
                {text}
              </span>
            </li>
          ))}
        </ol>
      </div>
    </>
  );
}

export default function OnboardingPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Onboarding />
    </Suspense>
  );
}
