import { Building2, LayoutDashboard, Search, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

/** Navigation is config, not business logic: permissions come from /auth/me. */
export interface NavItem {
  id: string;
  label: string;
  to: string;
  icon: ReactNode;
  permission?: string;
}

export const NAV_ITEMS: readonly NavItem[] = [
  { id: "DASH-01", label: "Dashboard", to: "/dashboard", icon: <LayoutDashboard size={18} /> },
  {
    id: "REC-01",
    label: "Patient registry",
    to: "/patients",
    icon: <Search size={18} />,
    permission: "patient:read",
  },
  {
    id: "ADM-01",
    label: "Administration",
    to: "/administration",
    icon: <Building2 size={18} />,
    permission: "organization:read",
  },
  {
    id: "SEC-01",
    label: "Users & roles",
    to: "/users",
    icon: <ShieldCheck size={18} />,
    permission: "user:manage",
  },
] as const;

export function visibleNavItems(permissions: readonly string[]): readonly NavItem[] {
  return NAV_ITEMS.filter((item) => !item.permission || permissions.includes(item.permission));
}

export function findNavItem(pathname: string): NavItem | null {
  return NAV_ITEMS.find((item) => pathname === item.to || pathname.startsWith(`${item.to}/`)) ?? null;
}
