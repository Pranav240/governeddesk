import { redirect } from "next/navigation";
import { createClient } from "@/lib/supabase/server";

export type Role = "admin" | "agent" | "approver";
// isDemo: the shared demo company visitors join (week 11); since week 12 each visitor sees only their own requests.
export type MyCompany = { id: string; name: string; role: Role; isDemo: boolean };

export const BUCKET = "policy-docs";

// Signed-in user or redirect to login. All queries run as this user, so RLS applies.
export async function requireUser() {
  const supabase = await createClient();
  const { data, error } = await supabase.auth.getClaims();
  if (error || !data?.claims) redirect("/auth/login");
  return { supabase, userId: data.claims.sub as string };
}

// The user's first company (oldest membership), or null if they have none.
// Filter on user_id: RLS also shows other members' rows in the same company.
export async function getMyCompany() {
  const { supabase, userId } = await requireUser();
  const { data, error } = await supabase
    .from("memberships")
    .select("role, companies(id, name, is_demo)")
    .eq("user_id", userId)
    .order("created_at", { ascending: true })
    .limit(1)
    .maybeSingle();

  if (error) throw new Error(`Could not load your company: ${error.message}`);

  const co = data?.companies as { id: string; name: string; is_demo: boolean } | null | undefined;
  const company: MyCompany | null =
    data && co ? { id: co.id, name: co.name, role: data.role as Role, isDemo: co.is_demo } : null;

  return { supabase, userId, company };
}
