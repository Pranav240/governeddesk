import { createClient } from "@/lib/supabase/server";
import { redirect } from "next/navigation";
import { type NextRequest } from "next/server";
import { safeNext } from "@/lib/safe-next";

// Upgrade phase 4: Supabase sends the user here after Google sign-in with a one-time code.
// Swap it for a session (cookies), then go on. A user with no company lands on /onboarding,
// which shows their invites or "ask your admin for an invite".
export async function GET(request: NextRequest) {
  const { searchParams } = new URL(request.url);
  const code = searchParams.get("code");
  const next = safeNext(searchParams.get("next"));

  const failed = searchParams.get("error_description") ?? searchParams.get("error");
  if (failed) redirect(`/auth/error?error=${encodeURIComponent(failed)}`);
  if (!code) redirect(`/auth/error?error=${encodeURIComponent("No sign-in code")}`);

  const supabase = await createClient();
  const { error } = await supabase.auth.exchangeCodeForSession(code);
  if (error) redirect(`/auth/error?error=${encodeURIComponent(error.message)}`);
  redirect(next);
}
