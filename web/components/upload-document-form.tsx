"use client";

import { createClient } from "@/lib/supabase/client";
import { apiPost } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Notice } from "@/components/notice";
import { Upload } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

const BUCKET = "policy-docs";
const MAX_BYTES = 10 * 1024 * 1024; // must match the bucket's file_size_limit

// Extension -> content type. Must stay within the bucket's allowed_mime_types.
const TYPES: Record<string, string> = {
  pdf: "application/pdf",
  txt: "text/plain",
  md: "text/markdown",
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
};

// These checks are for a friendly message only. The bucket enforces size and type on the server.
export function UploadDocumentForm({ companyId }: { companyId: string }) {
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const router = useRouter();

  const onSubmit = async (e: React.SubmitEvent<HTMLFormElement>) => {
    e.preventDefault();
    setError(null);
    setNotice(null);

    const file = fileRef.current?.files?.[0];
    if (!file) return setError("Choose a file first.");

    const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
    const contentType = TYPES[ext];
    if (!contentType) return setError("Only PDF, TXT, MD or DOCX files are allowed.");
    if (file.size === 0) return setError("That file is empty.");
    if (file.size > MAX_BYTES) return setError("File is larger than 10 MB.");

    setBusy(true);
    const supabase = createClient();
    const safeName = file.name.replace(/[^A-Za-z0-9._-]/g, "_").slice(-100);
    const path = `${companyId}/${crypto.randomUUID()}-${safeName}`;

    const up = await supabase.storage
      .from(BUCKET)
      .upload(path, file, { contentType, upsert: false });
    if (up.error) {
      setBusy(false);
      return setError(`Upload rejected: ${up.error.message}`);
    }

    const ins = await supabase
      .from("documents")
      .insert({
        company_id: companyId,
        title: file.name.slice(0, 200),
        storage_path: path,
      })
      .select("id")
      .single();
    if (ins.error) {
      // Do not leave a file with no document row pointing at it.
      const rm = await supabase.storage.from(BUCKET).remove([path]);
      setBusy(false);
      return setError(
        `Could not save the document (${ins.error.message}). ` +
          (rm.error ? `Cleanup also failed: ${rm.error.message}` : "The uploaded file was removed."),
      );
    }

    if (fileRef.current) fileRef.current.value = "";
    router.refresh();

    // Make it searchable straight away. If the API is down, the Process button can retry later.
    setNotice(`Uploaded ${file.name}. Processing...`);
    try {
      const r = await apiPost<{ chunks: number }>(`/ingest/${ins.data.id}`);
      setNotice(`Uploaded and processed ${file.name} (${r.chunks} chunks).`);
    } catch (e) {
      setError(
        `Uploaded ${file.name}, but processing failed: ${e instanceof Error ? e.message : "unknown error"}`,
      );
      setNotice(null);
    }
    setBusy(false);
    router.refresh();
  };

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4">
      <Label htmlFor="file">Policy file (PDF, TXT, MD, DOCX, max 10 MB)</Label>
      <Input id="file" ref={fileRef} type="file" accept=".pdf,.txt,.md,.docx" className="h-12 pl-2 pt-2.5" />
      {error && <Notice tone="error">{error}</Notice>}
      {notice && <Notice tone="success">{notice}</Notice>}
      <Button type="submit" disabled={busy} className="w-fit">
        <Upload aria-hidden />
        {busy ? "Uploading..." : "Upload"}
      </Button>
    </form>
  );
}
