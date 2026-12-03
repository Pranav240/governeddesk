"use client";

import { createClient } from "@/lib/supabase/client";
import type { AssistRow } from "@/lib/api";
import { useEffect, useState } from "react";

// The company's requests, newest first, kept live with Supabase Realtime.
// Reads run as the signed-in user, so RLS limits them (and the Realtime events) to their company.
export function useRequests(companyId: string, statuses?: string[]) {
  const [rows, setRows] = useState<AssistRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const key = statuses?.join(",") ?? "";

  useEffect(() => {
    const supabase = createClient();
    const wanted = (r: AssistRow) => !statuses || statuses.includes(r.status);
    let cancelled = false;

    let query = supabase
      .from("assist_requests")
      .select("*")
      .eq("company_id", companyId)
      .order("created_at", { ascending: false })
      .limit(50);
    if (statuses) query = query.in("status", statuses);
    query.then(({ data, error }) => {
      if (cancelled) return;
      if (error) setError(error.message);
      else setRows((data ?? []) as AssistRow[]);
    });

    const channel = supabase
      .channel(`requests-${companyId}-${key}`)
      .on(
        "postgres_changes",
        { event: "*", schema: "public", table: "assist_requests", filter: `company_id=eq.${companyId}` },
        (payload) => {
          const row = payload.new as AssistRow;
          if (!row?.id) return;
          setRows((prev) => {
            const rest = prev.filter((r) => r.id !== row.id);
            return wanted(row)
              ? [row, ...rest].sort((a, b) => b.created_at.localeCompare(a.created_at))
              : rest;
          });
        },
      )
      .subscribe();

    return () => {
      cancelled = true;
      supabase.removeChannel(channel);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [companyId, key]);

  return { rows, error, setRows };
}
