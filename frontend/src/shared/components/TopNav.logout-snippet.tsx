// Merge this component/handler into the EXISTING TopNav.tsx; preserve current nav UI.
"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { supabase } from "@/shared/lib/supabaseClient";

export function LogoutButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function logout() {
    if (!supabase) {
      router.replace("/login");
      return;
    }
    setBusy(true); setError("");
    try {
      const { error: signOutError } = await supabase.auth.signOut();
      if (signOutError) throw signOutError;
      router.replace("/login");
      router.refresh();
    } catch {
      setError("Logout failed. Please try again.");
    } finally { setBusy(false); }
  }

  return <div>
    <button type="button" onClick={logout} disabled={busy}>
      {busy ? "Logging out…" : "Logout"}
    </button>
    {error && <p role="alert">{error}</p>}
  </div>;
}
