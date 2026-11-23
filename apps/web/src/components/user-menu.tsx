"use client";

import { LogOut } from "lucide-react";
import { useEffect, useState } from "react";
import { signOut } from "@/lib/auth/actions";
import { createClient } from "@/lib/supabase/client";

export function UserMenu() {
  const [email, setEmail] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    createClient()
      .auth.getUser()
      .then(({ data }) => {
        if (!cancelled) setEmail(data.user?.email ?? null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="mt-auto border-t border-neutral-800 pt-4">
      <p className="truncate text-xs text-neutral-400" title={email ?? ""}>
        {email ?? "…"}
      </p>
      <form action={signOut}>
        <button
          type="submit"
          className="mt-2 flex items-center gap-2 text-sm text-neutral-400 hover:text-white"
        >
          <LogOut size={16} />
          Sign out
        </button>
      </form>
    </div>
  );
}