import { redirect } from "next/navigation";
import { Suspense } from "react";
import { getMyCompany } from "@/lib/company";
import { UploadDocumentForm } from "@/components/upload-document-form";
import { DeleteDocumentButton } from "@/components/delete-document-button";
import { ProcessDocumentButton } from "@/components/process-document-button";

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

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl font-bold">{company.name}</h1>
        <p className="text-sm text-muted-foreground">Your role: {company.role}</p>
      </div>

      {canUpload ? (
        <UploadDocumentForm companyId={company.id} />
      ) : (
        <p className="text-sm">Your role can read documents but not upload them.</p>
      )}

      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Documents ({docs.length})</h2>
        {error && (
          <p className="text-sm text-red-500">Could not load documents: {error.message}</p>
        )}
        {!error && docs.length === 0 && (
          <p className="text-sm text-muted-foreground">No documents yet.</p>
        )}
        <ul className="flex flex-col divide-y border rounded-md">
          {docs.map((d) => (
            <li key={d.id} className="flex items-center justify-between gap-4 p-3 text-sm">
              <div className="min-w-0">
                <p className="font-medium truncate">{d.title}</p>
                <p className="text-xs text-muted-foreground">
                  {d.status} · {new Date(d.created_at).toLocaleString()}
                </p>
              </div>
              <div className="flex items-start gap-2">
                {canUpload && d.status !== "ready" && d.status !== "processing" && (
                  <ProcessDocumentButton id={d.id} label={d.status === "failed" ? "Retry" : "Process"} />
                )}
                {canDelete && (
                  <DeleteDocumentButton id={d.id} title={d.title} storagePath={d.storage_path} />
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export default function DocumentsPage() {
  return (
    <Suspense fallback={<p className="text-sm">Loading...</p>}>
      <Documents />
    </Suspense>
  );
}
