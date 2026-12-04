import { redirect } from "next/navigation";
import { Suspense } from "react";
import { BookOpen, FileText, ShieldCheck, Trash2 } from "lucide-react";
import { getMyCompany } from "@/lib/company";
import { UploadDocumentForm } from "@/components/upload-document-form";
import { DeleteDocumentButton } from "@/components/delete-document-button";
import { ProcessDocumentButton } from "@/components/process-document-button";
import { Loading, PageHeader, Panel, Tip } from "@/components/page-header";
import { Notice } from "@/components/notice";
import { StatusBadge } from "@/components/status-badge";

type Doc = {
  id: string;
  title: string;
  storage_path: string;
  status: string;
  created_at: string;
};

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
