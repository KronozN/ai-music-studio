import Link from "next/link";
import { NAV_ITEMS } from "@/components/nav-items";

export function NavList({ pathname }: { pathname: string | null }) {
  return (
    <nav className="grid grid-cols-2 gap-1 md:grid-cols-1">
      {NAV_ITEMS.map(({ href, label, Icon }) => {
        const active =
          pathname !== null && (pathname === href || pathname.startsWith(`${href}/`));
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
  );
}