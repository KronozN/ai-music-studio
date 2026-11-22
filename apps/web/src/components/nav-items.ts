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

export const NAV_ITEMS = [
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