import Link from "next/link";
import { Suspense } from "react";
import { NavList } from "./nav-list";
import { SidebarNav } from "./sidebar-nav";
import { UserMenu } from "./user-menu";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen md:grid md:grid-cols-[240px_1fr]">
      <aside className="flex flex-col border-b border-neutral-800 bg-neutral-900 p-5 md:min-h-screen md:border-b-0 md:border-r">
        <Link href="/dashboard" className="mb-6 block text-lg font-semibold">
          AI Music Studio
        </Link>
        <Suspense fallback={<NavList pathname={null} />}>
          <SidebarNav />
        </Suspense>
        <UserMenu />
      </aside>
      <main className="min-w-0 p-5 md:p-8">{children}</main>
    </div>
  );
}