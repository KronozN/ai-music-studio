import { Suspense } from "react";
import { safeNext } from "@/lib/auth/redirect";
import { LoginForm } from "./login-form";

type SearchParams = Promise<{ next?: string | string[] }>;

async function LoginContent({ searchParams }: { searchParams: SearchParams }) {
  const { next } = await searchParams;
  return <LoginForm next={safeNext(Array.isArray(next) ? next[0] : next)} />;
}

export default function LoginPage({ searchParams }: { searchParams: SearchParams }) {
  return (
    <div className="w-full max-w-sm rounded-2xl border border-neutral-800 bg-neutral-900 p-6">
      <h1 className="text-xl font-semibold">Sign in</h1>
      <p className="mt-1 text-sm text-neutral-400">AI Music Studio</p>
      <div className="mt-6">
        <Suspense fallback={<p className="text-sm text-neutral-500">Loading…</p>}>
          <LoginContent searchParams={searchParams} />
        </Suspense>
      </div>
    </div>
  );
}