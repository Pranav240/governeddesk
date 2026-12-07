"use client";

import { createClient } from "@/lib/supabase/client";
import { clearAskHistory } from "@/lib/ask-history";
import { Button } from "@/components/ui/button";
import { LogOut } from "lucide-react";
import { useRouter } from "next/navigation";

export function LogoutButton() {
  const router = useRouter();

  const logout = async () => {
    clearAskHistory(); // shared laptops: the next person must not see these answers
    const supabase = createClient();
    await supabase.auth.signOut();
    router.push("/auth/login");
  };

  return (
    <Button variant="outline" size="sm" onClick={logout}>
      <LogOut aria-hidden />
      Log out
    </Button>
  );
}
