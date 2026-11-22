"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  Check,
  Clapperboard,
  Gauge,
  Library,
  ListMusic,
  Settings,
  ShieldCheck,
  Upload,
} from "lucide-react";

const nav = [
  { href: "/dashboard", label: "Dashboard", Icon: Gauge },
  { href: "/playlists", label: "Playlists", Icon: ListMusic },
  { href: "/music-library", label: "Music library", Icon: Library },
  { href: "/rights-management", label: "Rights management", Icon: ShieldCheck },
  { href: "/production", label: "Production", Icon: Activity },
  { href: "/approvals", label: "Approvals", Icon: Check },
  { href: "/videos", label: "Videos", Icon: Clapperboard },
  { href: "/youtube", label: "YouTube", Icon: Upload },
  { href: "/settings", label: "Settings", Icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="min-h-screen md:grid md:grid-cols-[240px_1fr]">
      <aside className="border-b border-neutral-800 bg-neutral-900 p-5 md:min-h-screen md:border-b-0 md:border-r">
        <Link href="/dashboard" className="mb-6 block text-lg font-semibold">
          AI Music Studio
        </Link>
        <nav className="grid grid-cols-2 gap-1 md:grid-cols-1">
          {nav.map(({ href, label, Icon }) => {
            const active = pathname === href || pathname.startsWith(`${href}/`);
            return (
              <Link
                key={href}
                href={href}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${
                  active
                    ? "bg-violet-500/20 text-violet-200"
                    : "text-neutral-400 hover:bg-neutral-800 hover:text-white"
                }`}
              >
                <Icon size={16} />
                {label}
              </Link>
            );
          })}
        </nav>
      </aside>
      <main className="min-w-0 p-5 md:p-8">{children}</main>
    </div>
  );
}
