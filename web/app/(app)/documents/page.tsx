import { redirect } from "next/navigation";
import { Suspense } from "react";
import { BookOpen, CreditCard, FileText, History, ShieldCheck, Trash2, UserPlus } from "lucide-react";
import { getMyCompany } from "@/lib/company";
import { UploadDocumentForm } from "@/components/upload-document-form";
import { DeleteDocumentButton } from "@/components/delete-document-button";
import { ProcessDocumentButton } from "@/components/process-document-button";
import { Loading, PageHeader, Panel, Tip } from "@/components/page-header";
import { Notice } from "@/components/notice";
import { StatusBadge } from "@/components/status-badge";
import { InviteForm } from "@/components/invite-form";
import { RevokeInviteButton } from "@/components/revoke-invite-button";
import { PlanPanel } from "@/components/plan-panel";
import { TranscriptsToggle } from "@/components/transcripts-toggle";

type Doc = {
  id: string;
  title: string;
  storage_path: string;
  status: string;
  created_at: string;
};

type OpenInvite = { id: string; email: string; role: string; expires_at: string };

async function Documents() {
  const { supabase, company } = await getMyCompany();
  if (!company) redirect("/onboarding");

  // RLS limits this to the user's companies; the filter picks the current one.
  const { data, error } = await supabase
    .from("documents")
    .select("id, title, storage_path, status, created_at")
    .eq("company_id", company.id)
    .order("created_at", { ascending: false });

  const docs = (data ?? []) as Doc[];
  const canUpload = company.role === "admin" || company.role === "agent";
  const canDelete = company.role === "admin";
  const ready = docs.filter((d) => d.status === "ready").length;

  // Upgrade phase 4: open invites. RLS shows them to admins only, so others get an empty list.
  const invites = canDelete
    ? (((
        await supabase
          .from("invites")
          .select("id, email, role, expires_at")
          .eq("company_id", company.id)
          .is("accepted_at", null)
          .order("created_at", { ascending: false })
      ).data ?? []) as OpenInvite[])
    : [];

  // Upgrade phase 5: plan and limits (members read their company; plan_limits is readable to signed-in users).
  const billing = canDelete && !company.isDemo
    ? await Promise.all([
        supabase.from("companies").select("plan").eq("id", company.id).single(),
        supabase.from("plan_limits").select("plan, daily_usd, price_paise").order("price_paise"),
      ])
    : null;
  const plan = (billing?.[0].data?.plan as string | undefined) ?? "free";
  const limits = (billing?.[1].data ?? []) as { plan: string; daily_usd: number; price_paise: number }[];

  return (
    <>
      <PageHeader icon={BookOpen} tag="Policy library" title={company.name}>
        <p>Upload the policies your team answers from. Only people in {company.name} can see them.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <span className="rounded-full bg-accent px-3 py-1 text-xs font-semibold text-heading ring-1 ring-sage/40">
            Your role: {company.role}
          </span>
          <span className="rounded-full bg-secondary px-3 py-1 text-xs font-semibold text-heading">
            {ready} of {docs.length} ready
          </span>
        </div>
      </PageHeader>

      <div className="grid gap-8 lg:grid-cols-[1.4fr_1fr]">
        <Panel title="Add a document" marker={1}>
          {canUpload ? (
            <UploadDocumentForm companyId={company.id} />
          ) : (
            <Notice>Your role can read documents but not upload them.</Notice>
          )}
        </Panel>
        <div className="flex flex-col gap-4">
          <Tip icon={FileText} title="What works best">
            Short, plain policies: returns, shipping, leave. PDF, TXT, MD or DOCX, up to 10 MB.
          </Tip>
          <Tip icon={ShieldCheck} title="Private to your company">
            Row Level Security in the database keeps other companies out.
          </Tip>
          {canDelete && (
            <Tip icon={Trash2} title="Deleting">
              Removes the document and its file for good.
            </Tip>
          )}
        </div>
      </div>

      <Panel title="Documents" marker={2} aside={<span className="text-sm text-muted-foreground">{docs.length} total</span>}>
        {error && <Notice tone="error">Could not load documents: {error.message}</Notice>}
        {!error && docs.length === 0 && (
          <div className="flex flex-col items-center gap-3 rounded-3xl border border-dashed border-foreground/30 px-6 py-10 text-center">
            <span className="grid size-14 place-items-center rounded-full bg-accent">
              <FileText className="size-6 text-primary" aria-hidden />
            </span>
            <p className="text-sm text-muted-foreground">No documents yet. Upload one above to start asking.</p>
          </div>
        )}
        {docs.length > 0 && (
          <ul className="flex flex-col gap-3">
            {docs.map((d) => (
              <li
                key={d.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-3xl bg-background px-4 py-3 ring-1 ring-border/70"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-card ring-1 ring-border">
                    <FileText className="size-5 text-foreground" aria-hidden />
                  </span>
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-heading">{d.title}</p>
                    <p className="text-xs text-muted-foreground">{new Date(d.created_at).toLocaleString()}</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={d.status} kind="document" />
                  {canUpload && d.status !== "ready" && d.status !== "processing" && (
                    <ProcessDocumentButton id={d.id} label={d.status === "failed" ? "Retry" : "Process"} />
                  )}
                  {canDelete && <DeleteDocumentButton id={d.id} title={d.title} storagePath={d.storage_path} />}
                </div>
              </li>
            ))}
          </ul>
        )}
      </Panel>

      {billing && (
        <Panel title="Plan" marker={<CreditCard className="size-4" aria-hidden />}>
          <PlanPanel companyId={company.id} plan={plan} limits={limits} />
        </Panel>
      )}

      {canDelete && !company.isDemo && (
        <Panel title="Saved transcripts" marker={<History className="size-4" aria-hidden />}>
          <TranscriptsToggle companyId={company.id} />
        </Panel>
      )}

      {canDelete && !company.isDemo && (
        <Panel title="Invite people" marker={<UserPlus className="size-4" aria-hidden />}>
          <div className="grid gap-8 lg:grid-cols-[1fr_1fr]">
            <InviteForm companyId={company.id} />
            <div className="flex flex-col gap-3">
              <p className="text-sm font-semibold text-heading">Open invites</p>
              {invites.length === 0 && <p className="text-sm text-muted-foreground">None.</p>}
              <ul className="flex flex-col gap-2">
                {invites.map((i) => {
                  const expired = new Date(i.expires_at) <= new Date();
                  return (
                    <li key={i.id} className="flex flex-wrap items-center justify-between gap-3 rounded-3xl bg-background px-4 py-2 ring-1 ring-border/70">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-heading">{i.email}</p>
                        <p className="text-xs text-muted-foreground">
                          {i.role}, {expired ? "expired" : `expires ${new Date(i.expires_at).toLocaleDateString()}`}
                        </p>
                      </div>
                      <RevokeInviteButton id={i.id} email={i.email} />
                    </li>
                  );
                })}
              </ul>
            </div>
          </div>
        </Panel>
      )}
    </>
  );
}

export default function DocumentsPage() {
  return (
    <Suspense fallback={<Loading />}>
      <Documents />
    </Suspense>
  );
}
