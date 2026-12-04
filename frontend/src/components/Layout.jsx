import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import {
  BellRing,
  CalendarDays,
  CheckSquare,
  FolderKanban,
  Github,
  History,
  Inbox,
  LayoutDashboard,
  Link2,
  LogOut,
  Menu,
  Settings,
  ShieldAlert,
  ShieldCheck,
  GitPullRequest,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useApi } from "../hooks/useApi";
import { ROLE_LABELS, initials } from "../lib/format";
import { Badge } from "./ui";

const NAV = [
  {
    section: "Overview",
    items: [{ to: "/dashboard", label: "Dashboard", icon: LayoutDashboard }],
  },
  {
    section: "Delivery",
    items: [
      { to: "/projects", label: "Projects", icon: FolderKanban },
      { to: "/meetings", label: "Meetings", icon: CalendarDays },
      { to: "/action-items", label: "Action items", icon: CheckSquare },
      { to: "/risks", label: "Risks & issues", icon: ShieldAlert },
      { to: "/scope-changes", label: "Scope changes", icon: GitPullRequest },
      { to: "/alerts", label: "Deadline alerts", icon: BellRing },
    ],
  },
  {
    section: "AI workflow",
    managerOnly: true,
    items: [{ to: "/review-queue", label: "Review & approval", icon: Inbox }],
  },
  {
    section: "Tooling",
    items: [
      { to: "/integrations/jira", label: "Jira", icon: Link2 },
      { to: "/integrations/github", label: "GitHub", icon: Github },
      { to: "/history", label: "Change history", icon: History },
    ],
  },
  {
    section: "Workspace",
    items: [
      { to: "/team", label: "Team", icon: Users },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

function SidebarContent({ onNavigate }) {
  const { user, isManager, logout } = useAuth();
  return (
    <div className="flex h-full flex-col bg-ink-900 text-ink-300">
      <div className="flex items-center gap-3 px-5 py-5">
        <div className="grid h-9 w-9 place-items-center rounded-lg bg-gradient-to-br from-brand-400 to-brand-600 text-white shadow-lg shadow-brand-900/40">
          <Sparkles size={18} />
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-white">Atlas PM</p>
          <p className="truncate text-[11px] text-ink-400">AI Project Manager Agent</p>
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto scroll-thin px-3 pb-4">
        {NAV.map((group) => {
          if (group.managerOnly && !isManager) return null;
          return (
            <div key={group.section} className="mb-5">
              <p className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.16em] text-ink-500">
                {group.section}
              </p>
              <ul className="space-y-0.5">
                {group.items.map((item) => (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      onClick={onNavigate}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${
                          isActive
                            ? "bg-white/10 font-semibold text-white"
                            : "text-ink-300 hover:bg-white/5 hover:text-white"
                        }`
                      }
                    >
                      <item.icon size={16} className="shrink-0" />
                      <span className="truncate">{item.label}</span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </nav>

      <div className="border-t border-white/10 px-4 py-4">
        <div className="mb-3 flex items-start gap-2 rounded-lg bg-emerald-500/10 px-3 py-2.5 text-[11px] leading-snug text-emerald-300">
          <ShieldCheck size={14} className="mt-0.5 shrink-0" />
          <span>Every AI change requires human approval before Jira is updated.</span>
        </div>
        <div className="flex items-center gap-2.5">
          <span className="grid h-8 w-8 place-items-center rounded-full bg-brand-500/20 text-xs font-semibold text-brand-200">
            {initials(user?.full_name)}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-white">{user?.full_name}</p>
            <p className="truncate text-[11px] text-ink-400">{ROLE_LABELS[user?.role]}</p>
          </div>
          <button
            type="button"
            onClick={logout}
            title="Sign out"
            className="rounded-md p-1.5 text-ink-400 hover:bg-white/10 hover:text-white"
          >
            <LogOut size={15} />
          </button>
        </div>
      </div>
    </div>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const { user } = useAuth();
  const { data: notifications } = useApi("/notifications");
  const unread = (notifications || []).filter((item) => !item.read_at).length;

  useEffect(() => {
    setOpen(false);
  }, [location.pathname]);

  return (
    <div className="flex h-full min-h-screen bg-ink-50">
      <aside className="hidden w-60 shrink-0 lg:block">
        <div className="fixed inset-y-0 left-0 w-60">
          <SidebarContent />
        </div>
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-ink-900/50" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-64">
            <SidebarContent onNavigate={() => setOpen(false)} />
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="absolute right-3 top-4 rounded-md p-1.5 text-ink-300 hover:bg-white/10"
            >
              <X size={18} />
            </button>
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-ink-200 bg-white/90 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="rounded-lg p-2 text-ink-500 hover:bg-ink-100 lg:hidden"
            >
              <Menu size={18} />
            </button>
            <div className="hidden items-center gap-2 text-xs text-ink-500 sm:flex">
              <ShieldCheck size={14} className="text-emerald-500" />
              <span>Approval-gated workspace</span>
              <span className="text-ink-300">•</span>
              <span>Northwind Labs</span>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Badge tone="indigo">{ROLE_LABELS[user?.role]}</Badge>
            <NavLink
              to="/alerts"
              className="relative rounded-lg p-2 text-ink-500 hover:bg-ink-100"
              title="Alerts"
            >
              <BellRing size={17} />
              {unread > 0 && (
                <span className="absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-rose-500 px-1 text-[10px] font-bold text-white">
                  {unread > 9 ? "9+" : unread}
                </span>
              )}
            </NavLink>
            <span className="grid h-8 w-8 place-items-center rounded-full bg-brand-100 text-xs font-semibold text-brand-700">
              {initials(user?.full_name)}
            </span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
