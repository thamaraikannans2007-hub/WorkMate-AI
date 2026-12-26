import {
  BookOpenCheck,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  LayoutDashboard,
  LifeBuoy,
  Menu,
  MessageCircle,
  Mic2,
  Settings2,
  X,
  Bell,
} from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router";
import { useState, type ReactElement } from "react";
import type { LucideIcon } from "lucide-react";

type NavigationIcon = LucideIcon;

const navigation: { label: string; to: string; icon: NavigationIcon }[] = [
  { label: "Dashboard", to: "/", icon: LayoutDashboard },
  { label: "AI Assistant", to: "/assistant", icon: MessageCircle },
  { label: "Voice Assistant", to: "/voice", icon: Mic2 },
  { label: "Leave Management", to: "/leave", icon: CalendarDays },
  { label: "Support Tickets", to: "/tickets", icon: LifeBuoy },
  { label: "Policy Centre", to: "/policies", icon: BookOpenCheck },
  { label: "Settings", to: "/settings", icon: Settings2 },
];

const pageTitles: Record<string, string> = {
  "/": "Dashboard",
  "/assistant": "AI Assistant",
  "/voice": "Voice Assistant",
  "/leave": "Leave Management",
  "/tickets": "Support Tickets",
  "/policies": "Policy Centre",
  "/settings": "Settings",
};

export function AppShell(): ReactElement {
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const title = pageTitles[location.pathname] ?? "WorkMate AI";

  return (
    <div className="min-h-screen bg-canvas md:flex">
      {mobileOpen && (
        <button
          aria-label="Close navigation drawer"
          className="fixed inset-0 z-30 bg-slate-950/35 md:hidden"
          onClick={() => setMobileOpen(false)}
          type="button"
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-[17rem] flex-col border-r border-line bg-white transition-[width,transform] md:sticky md:top-0 md:h-screen md:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        } ${collapsed ? "md:w-[5.25rem]" : "md:w-[17rem]"}`}
      >
        <div className="flex h-[76px] items-center gap-3 border-b border-line px-5">
          <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-700 text-sm font-bold text-white">
            W
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-ink">WorkMate AI</p>
              <p className="text-xs text-muted">People support workspace</p>
            </div>
          )}
          <button
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="ml-auto hidden rounded-lg p-2 text-muted hover:bg-slate-100 hover:text-ink md:inline-flex"
            onClick={() => setCollapsed((value) => !value)}
            type="button"
          >
            {collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}
          </button>
          <button
            aria-label="Close navigation drawer"
            className="ml-auto rounded-lg p-2 text-muted hover:bg-slate-100 md:hidden"
            onClick={() => setMobileOpen(false)}
            type="button"
          >
            <X size={18} />
          </button>
        </div>

        <nav aria-label="Main navigation" className="flex-1 space-y-1 px-3 py-5">
          <p className={`mb-3 px-3 text-[11px] font-semibold uppercase tracking-[0.13em] text-slate-400 ${collapsed ? "md:hidden" : ""}`}>
            Workspace
          </p>
          {navigation.map(({ label, to, icon: Icon }) => (
            <NavLink
              aria-label={collapsed ? label : undefined}
              className={({ isActive }) =>
                `group flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-brand-50 text-brand-800"
                    : "text-slate-600 hover:bg-slate-50 hover:text-ink"
                } ${collapsed ? "md:justify-center md:px-2" : ""}`
              }
              end={to === "/"}
              key={to}
              onClick={() => setMobileOpen(false)}
              title={collapsed ? label : undefined}
              to={to}
            >
              <Icon aria-hidden="true" className="shrink-0" size={19} />
              <span className={collapsed ? "md:hidden" : ""}>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-line p-3">
          <div className={`flex items-center gap-3 rounded-xl bg-slate-50 p-3 ${collapsed ? "md:justify-center md:px-2" : ""}`}>
            <div className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-100 text-xs font-semibold text-brand-800">
              WM
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-ink">Demo workspace</p>
                <p className="truncate text-[11px] text-muted">Not authenticated</p>
              </div>
            )}
          </div>
        </div>
      </aside>

      <main className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex h-[76px] items-center justify-between border-b border-line bg-white/95 px-4 backdrop-blur sm:px-7">
          <div className="flex items-center gap-3">
            <button
              aria-label="Open navigation menu"
              className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 md:hidden"
              onClick={() => setMobileOpen(true)}
              type="button"
            >
              <Menu size={20} />
            </button>
            <div>
              <p className="text-xs text-muted">WorkMate AI</p>
              <h1 className="text-base font-semibold text-ink">{title}</h1>
            </div>
          </div>
          <div className="flex items-center gap-2 sm:gap-4">
            <span className="hidden rounded-full border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-800 sm:inline-flex">
              Demo mode
            </span>
            <button
              aria-label="Notifications are not available"
              className="rounded-lg p-2 text-slate-400"
              disabled
              title="Notifications are not available"
              type="button"
            >
              <Bell size={19} />
            </button>
            <div className="hidden border-l border-line pl-4 sm:block">
              <p className="text-xs font-semibold text-ink">Guest session</p>
              <p className="text-[11px] text-muted">Employee access unavailable</p>
            </div>
          </div>
        </header>
        <div className="mx-auto w-full max-w-6xl px-4 py-6 sm:px-7 sm:py-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
