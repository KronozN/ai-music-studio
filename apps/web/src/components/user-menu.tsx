"use client";

import { LogOut } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { signOut } from "@/lib/auth/actions";
import { createClient } from "@/lib/supabase/client";

export function UserMenu() {
  const [email, setEmail] = useState<string | null>(null);
  const [workspace, setWorkspace] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    createClient()
      .auth.getUser()
      .then(({ data }) => {
        if (!cancelled) setEmail(data.user?.email ?? null);
      });

    api
      .me()
      .then((me) => {
        if (!cancelled) setWorkspace(`${me.workspace.name} · ${me.workspace.role}`);
      })
      .catch((error: Error) => {
        if (!cancelled) setApiError(error.message);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="mt-auto border-t border-neutral-800 pt-4">
      <p className="truncate text-xs text-neutral-300" title={email ?? ""}>
        {email ?? "…"}
      </p>
      {workspace && <p className="truncate text-xs text-neutral-500">{workspace}</p>}
      {apiError && (
        <p role="alert" className="mt-1 text-xs text-red-400">
          API: {apiError}
        </p>
      )}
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