import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { BellRing, CalendarClock, CheckCheck, Inbox, Plug, ShieldAlert } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { Badge, Card, CardHeader, EmptyState, ErrorBanner, Loading, PageHeader, StatCard } from "../components/ui";
import { STATUS_TONE, fmtDate, fmtDateTime, fromNow, titleize } from "../lib/format";

const KIND_ICONS = {
  overdue: CalendarClock,
  due_soon: CalendarClock,
  deadline: ShieldAlert,
  approval: Inbox,
  integration: Plug,
};

const TARGETS = {
  overdue: "/action-items",
  due_soon: "/action-items",
  deadline: "/projects",
  approval: "/review-queue",
  integration: "/review-queue",
};

export default function Alerts() {
  const alerts = useApi("/alerts");
  const notifications = useApi("/notifications");
  const [kind, setKind] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const rows = useMemo(() => {
    const list = alerts.data || [];
    return kind === "all" ? list : list.filter((alert) => alert.kind === kind);
  }, [alerts.data, kind]);

  const stats = useMemo(() => {
    const list = alerts.data || [];
    return {
      critical: list.filter((alert) => alert.severity === "critical").length,
      overdue: list.filter((alert) => alert.kind === "overdue").length,
      approvals: list.filter((alert) => alert.kind === "approval").length,
      unread: (notifications.data || []).filter((item) => !item.read_at).length,
    };
  }, [alerts.data, notifications.data]);

  async function markAllRead() {
    setBusy(true);
    setError("");
    try {
      await api.post("/notifications/read-all");
      notifications.refresh();
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function markRead(id) {
    try {
      await api.post(`/notifications/${id}/read`);
      notifications.refresh();
    } catch (err) {
      setError(apiError(err));
    }
  }

  if (alerts.loading) return <Loading label="Scanning deadlines…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Monitoring"
        title="Deadline alerts"
        description="Overdue tasks, near-term commitments, project deadline risk and AI drafts waiting for a decision."
        actions={
          <button type="button" className="btn-secondary" onClick={markAllRead} disabled={busy}>
            <CheckCheck size={15} /> Mark notifications read
          </button>
        }
      />

      <ErrorBanner message={alerts.error || error} onRetry={alerts.refresh} />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Critical" value={stats.critical} icon={ShieldAlert} tone={stats.critical ? "red" : "slate"} />
        <StatCard label="Overdue" value={stats.overdue} icon={CalendarClock} tone={stats.overdue ? "amber" : "slate"} />
        <StatCard label="Awaiting approval" value={stats.approvals} icon={Inbox} tone={stats.approvals ? "amber" : "slate"} />
        <StatCard label="Unread notifications" value={stats.unread} icon={BellRing} tone="blue" />
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_380px]">
        <div>
          <div className="mb-3 flex flex-wrap gap-1.5">
            {["all", "overdue", "due_soon", "deadline", "approval", "integration"].map((item) => (
              <button
                key={item}
                type="button"
                onClick={() => setKind(item)}
                className={`rounded-full px-3 py-1 text-xs font-medium ${
                  kind === item ? "bg-ink-900 text-white" : "bg-white text-ink-600 ring-1 ring-ink-200 hover:bg-ink-50"
                }`}
              >
                {item === "all" ? "All" : titleize(item)}
              </button>
            ))}
          </div>

          {rows.length === 0 ? (
            <EmptyState icon={BellRing} title="No alerts" description="Nothing is overdue and no drafts are waiting." />
          ) : (
            <div className="space-y-2">
              {rows.map((alert) => {
                const Icon = KIND_ICONS[alert.kind] || BellRing;
                const href =
                  alert.kind === "deadline" && alert.project_id
                    ? `/projects/${alert.project_id}`
                    : TARGETS[alert.kind] || "/dashboard";
                return (
                  <Link
                    key={alert.id}
                    to={href}
                    className="card flex items-start gap-3 p-4 transition hover:border-brand-300"
                  >
                    <span
                      className={`mt-0.5 rounded-lg p-2 ${
                        alert.severity === "critical"
                          ? "bg-rose-50 text-rose-600"
                          : alert.severity === "high"
                          ? "bg-amber-50 text-amber-600"
                          : "bg-sky-50 text-sky-600"
                      }`}
                    >
                      <Icon size={16} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone={STATUS_TONE[alert.severity] || "slate"}>{titleize(alert.severity)}</Badge>
                        <Badge tone="slate">{titleize(alert.kind)}</Badge>
                        {alert.project_name && <span className="text-[11px] text-ink-400">{alert.project_name}</span>}
                      </div>
                      <p className="mt-1 text-sm font-medium text-ink-800">{alert.title}</p>
                      <p className="text-xs text-ink-500">{alert.detail}</p>
                    </div>
                    <div className="shrink-0 text-right">
                      <p className="text-[11px] text-ink-500">{alert.due_date ? fmtDate(alert.due_date) : ""}</p>
                      {alert.days != null && (
                        <p className={`text-[11px] ${alert.days < 0 ? "font-semibold text-rose-600" : "text-ink-400"}`}>
                          {alert.days < 0 ? `${Math.abs(alert.days)}d overdue` : alert.days === 0 ? "today" : `in ${alert.days}d`}
                        </p>
                      )}
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </div>

        <Card className="self-start">
          <CardHeader title="Notifications" description="Sent only after an approved change" />
          <div className="max-h-[560px] divide-y divide-ink-100 overflow-y-auto scroll-thin">
            {(notifications.data || []).length === 0 ? (
              <p className="px-5 py-6 text-sm text-ink-500">No notifications yet.</p>
            ) : (
              notifications.data.map((note) => (
                <div key={note.id} className={`px-5 py-3 ${note.read_at ? "opacity-70" : ""}`}>
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium text-ink-800">{note.title}</p>
                    {!note.read_at && <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-brand-500" />}
                  </div>
                  {note.body && <p className="mt-0.5 text-xs text-ink-500">{note.body}</p>}
                  <div className="mt-1 flex items-center justify-between">
                    <span className="text-[11px] text-ink-400">
                      {fromNow(note.created_at)} · {fmtDateTime(note.created_at)}
                    </span>
                    {!note.read_at && (
                      <button
                        type="button"
                        onClick={() => markRead(note.id)}
                        className="text-[11px] font-semibold text-brand-600 hover:underline"
                      >
                        Mark read
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
