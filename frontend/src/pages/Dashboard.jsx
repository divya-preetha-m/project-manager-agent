import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowUpRight,
  BellRing,
  CalendarDays,
  CheckCircle2,
  Clock,
  FolderKanban,
  Github,
  Inbox,
  ListChecks,
  ShieldAlert,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "../context/AuthContext";
import { useApi } from "../hooks/useApi";
import { Badge, Card, CardHeader, EmptyState, ErrorBanner, Loading, Notice, ProgressBar, StatCard } from "../components/ui";
import { STATUS_TONE, daysUntil, fmtDate, fmtDateTime, fromNow, titleize } from "../lib/format";

const STATUS_COLORS = {
  todo: "#94a3b8",
  in_progress: "#6366f1",
  blocked: "#f59e0b",
  done: "#10b981",
};

export default function Dashboard() {
  const { user, canApprove } = useAuth();
  const { data, loading, error, refresh } = useApi("/dashboard");

  if (loading) return <Loading label="Building your delivery picture…" />;
  if (error) return <ErrorBanner message={error} onRetry={refresh} />;
  if (!data) return null;

  const { stats, projects, recent_meetings, upcoming_deadlines, recent_activity, pending_drafts, task_breakdown, alerts, integrations } =
    data;
  const mockIntegrations = (integrations || []).filter((item) => item.mode === "mock" || item.mode === "disabled");
  const chartTasks = (task_breakdown || []).map((item) => ({
    name: titleize(item.name),
    value: item.value,
    key: item.name,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-brand-600">Delivery overview</p>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-900">
            Welcome back, {user?.full_name?.split(" ")[0]}
          </h1>
          <p className="mt-1 text-sm text-ink-500">
            {canApprove
              ? "Review AI drafts, watch the deadlines, and approve only what the evidence supports."
              : "Your action items, deadlines and project health at a glance."}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link to="/meetings/upload" className="btn-primary">
            <Sparkles size={15} /> New transcript
          </Link>
          {canApprove && (
            <Link to="/review-queue" className="btn-secondary">
              <Inbox size={15} /> Review queue
              {stats.pending_approvals > 0 && (
                <span className="ml-1 rounded-full bg-amber-100 px-1.5 text-[11px] font-semibold text-amber-700">
                  {stats.pending_approvals}
                </span>
              )}
            </Link>
          )}
        </div>
      </div>

      {mockIntegrations.length > 0 && (
        <Notice tone="amber" icon={AlertTriangle}>
          <span className="font-semibold">Development mode.</span>{" "}
          {mockIntegrations.map((item) => item.provider).join(", ")} running on clearly-labelled mock adapters.
          No live provider calls are made until credentials are supplied in{" "}
          <Link to="/settings" className="font-semibold underline">
            Settings
          </Link>
          .
        </Notice>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6">
        <StatCard label="Total projects" value={stats.total_projects} icon={FolderKanban} hint="In your workspace" />
        <StatCard label="Active tasks" value={stats.active_tasks} icon={ListChecks} tone="blue" hint="To do + in progress" />
        <StatCard label="Completed" value={stats.completed_tasks} icon={CheckCircle2} tone="green" hint="Approved work delivered" />
        <StatCard label="Overdue" value={stats.overdue_tasks} icon={Clock} tone={stats.overdue_tasks ? "red" : "slate"} hint="Past due, not done" />
        <StatCard
          label={canApprove ? "Pending approvals" : "AI drafts"}
          value={canApprove ? stats.pending_approvals : "—"}
          icon={Sparkles}
          tone={stats.pending_approvals ? "amber" : "slate"}
          hint={canApprove ? "Awaiting your decision" : "Manager-only queue"}
        />
        <StatCard label="Avg progress" value={`${stats.avg_progress}%`} icon={TrendingUp} tone="green" hint="Across project plans" />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Project progress" description="Approved action items completed per project" />
          <div className="h-64 px-3 py-4">
            {projects.length === 0 ? (
              <EmptyState title="No projects yet" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={projects} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="key" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#94a3b8" }} axisLine={false} tickLine={false} />
                  <Tooltip
                    formatter={(value) => [`${value}%`, "Progress"]}
                    contentStyle={{ borderRadius: 8, border: "1px solid #e2e8f0", fontSize: 12 }}
                  />
                  <Bar dataKey="progress_percent" radius={[6, 6, 0, 0]} fill="#6366f1" maxBarSize={54} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader title="Task status" description={`${stats.active_tasks + stats.completed_tasks} tracked items`} />
          <div className="flex h-64 flex-col items-center justify-center gap-2 px-4">
            {chartTasks.length === 0 ? (
              <EmptyState title="No tasks yet" />
            ) : (
              <>
                <ResponsiveContainer width="100%" height="75%">
                  <PieChart>
                    <Pie data={chartTasks} dataKey="value" nameKey="name" innerRadius={48} outerRadius={78} paddingAngle={2}>
                      {chartTasks.map((entry) => (
                        <Cell key={entry.key} fill={STATUS_COLORS[entry.key] || "#a5b4fc"} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={{ borderRadius: 8, border: "1px solid #e2e8f0", fontSize: 12 }} />
                  </PieChart>
                </ResponsiveContainer>
                <div className="flex flex-wrap justify-center gap-x-4 gap-y-1">
                  {chartTasks.map((entry) => (
                    <span key={entry.key} className="flex items-center gap-1.5 text-[11px] text-ink-500">
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ background: STATUS_COLORS[entry.key] || "#a5b4fc" }}
                      />
                      {entry.name} · {entry.value}
                    </span>
                  ))}
                </div>
              </>
            )}
          </div>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        {canApprove && (
          <Card className="lg:col-span-2">
            <CardHeader
              title="Awaiting your review"
              description="Nothing is written to Jira until you approve"
              action={
                <Link to="/review-queue" className="text-xs font-semibold text-brand-600 hover:underline">
                  Open queue
                </Link>
              }
            />
            <div className="divide-y divide-ink-100">
              {pending_drafts.length === 0 ? (
                <div className="px-5 py-8 text-center text-sm text-ink-500">
                  <CheckCircle2 size={20} className="mx-auto mb-2 text-emerald-500" />
                  No drafts pending. Upload a transcript to generate new ones.
                </div>
              ) : (
                pending_drafts.map((draft) => (
                  <Link
                    key={draft.id}
                    to="/review-queue"
                    className="flex items-start justify-between gap-4 px-5 py-3 transition hover:bg-ink-50"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <Badge tone="indigo">{titleize(draft.draft_type)}</Badge>
                        <span className="text-xs text-ink-400">{Math.round(draft.confidence * 100)}% confidence</span>
                      </div>
                      <p className="mt-1 truncate text-sm font-medium text-ink-800">{draft.title}</p>
                      <p className="mt-0.5 text-xs text-ink-500">
                        {projects.find((project) => project.id === draft.project_id)?.name || `Project #${draft.project_id}`}
                      </p>
                    </div>
                    <ArrowUpRight size={16} className="mt-1 shrink-0 text-ink-400" />
                  </Link>
                ))
              )}
            </div>
          </Card>
        )}

        <Card className={canApprove ? "" : "lg:col-span-2"}>
          <CardHeader
            title="Deadline alerts"
            description="Overdue and at-risk work"
            action={
              <Link to="/alerts" className="text-xs font-semibold text-brand-600 hover:underline">
                View all
              </Link>
            }
          />
          <div className="divide-y divide-ink-100">
            {alerts.length === 0 ? (
              <div className="px-5 py-8 text-center text-sm text-ink-500">No alerts. Delivery is on track.</div>
            ) : (
              alerts.slice(0, 5).map((alert) => (
                <div key={alert.id} className="flex items-start gap-3 px-5 py-3">
                  <span
                    className={`mt-1 h-2 w-2 shrink-0 rounded-full ${
                      alert.severity === "critical" ? "bg-rose-500" : alert.severity === "high" ? "bg-amber-500" : "bg-sky-500"
                    }`}
                  />
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink-800">{alert.title}</p>
                    <p className="text-xs text-ink-500">
                      {alert.project_name} · {alert.detail}
                    </p>
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>

        <Card>
          <CardHeader title="Project health" description="Live portfolio view" />
          <div className="space-y-4 px-5 py-4">
            {projects.slice(0, 5).map((project) => (
              <Link key={project.id} to={`/projects/${project.id}`} className="block">
                <div className="mb-1 flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-medium text-ink-800">{project.name}</span>
                  <Badge tone={STATUS_TONE[project.health] || "slate"}>{titleize(project.health)}</Badge>
                </div>
                <ProgressBar
                  value={project.progress_percent}
                  tone={project.health === "critical" ? "red" : project.health === "at_risk" ? "amber" : "green"}
                />
                <div className="mt-1 flex justify-between text-[11px] text-ink-400">
                  <span>{project.progress_percent}% complete</span>
                  <span>{project.overdue_action_items} overdue</span>
                </div>
              </Link>
            ))}
            {projects.length === 0 && <p className="text-sm text-ink-500">No projects assigned.</p>}
          </div>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader title="Recent meetings" description="Private meetings are hidden from agents" />
          <div className="divide-y divide-ink-100">
            {recent_meetings.length === 0 ? (
              <div className="px-5 py-6 text-sm text-ink-500">No meetings recorded yet.</div>
            ) : (
              recent_meetings.map((meeting) => (
                <Link key={meeting.id} to={`/meetings/${meeting.id}`} className="flex items-start gap-3 px-5 py-3 hover:bg-ink-50">
                  <span className="mt-0.5 rounded-lg bg-brand-50 p-1.5 text-brand-600">
                    <CalendarDays size={14} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-ink-800">{meeting.title}</p>
                    <p className="text-xs text-ink-500">
                      {fmtDate(meeting.meeting_date)} · {meeting.line_count} lines
                    </p>
                  </div>
                  <Badge tone={STATUS_TONE[meeting.status] || "slate"}>{titleize(meeting.status)}</Badge>
                </Link>
              ))
            )}
          </div>
        </Card>

        <Card>
          <CardHeader title="Upcoming deadlines" description="Next commitments from approved work" />
          <div className="divide-y divide-ink-100">
            {upcoming_deadlines.length === 0 ? (
              <div className="px-5 py-6 text-sm text-ink-500">No upcoming deadlines.</div>
            ) : (
              upcoming_deadlines.map((item) => {
                const days = daysUntil(item.due_date);
                return (
                  <div key={item.id} className="flex items-start justify-between gap-3 px-5 py-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink-800">{item.title}</p>
                      <p className="text-xs text-ink-500">
                        {item.project_name || "Project"} · {item.owner_name || "Unassigned"}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-xs font-medium text-ink-700">{fmtDate(item.due_date)}</p>
                      <p className={`text-[11px] ${days <= 2 ? "text-amber-600" : "text-ink-400"}`}>
                        {days === 0 ? "Today" : `in ${days}d`}
                      </p>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Recent GitHub activity"
            description="Matched to Jira with confidence scores"
            action={<Github size={16} className="text-ink-400" />}
          />
          <div className="divide-y divide-ink-100">
            {recent_activity.length === 0 ? (
              <div className="px-5 py-6 text-sm text-ink-500">No synced activity.</div>
            ) : (
              recent_activity.map((activity) => (
                <div key={activity.id} className="flex items-start gap-3 px-5 py-3">
                  <span className="mt-0.5 rounded-lg bg-ink-100 p-1.5 text-ink-600">
                    <Github size={13} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-ink-800">{activity.title}</p>
                    <p className="text-xs text-ink-500">
                      {activity.kind.replace("_", " ")} · {activity.matched_jira_key || "unmatched"} ·{" "}
                      {activity.match_confidence ? `${Math.round(activity.match_confidence * 100)}%` : "—"}
                    </p>
                  </div>
                  <span className="whitespace-nowrap text-[11px] text-ink-400">{fromNow(activity.occurred_at)}</span>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Link to="/risks" className="card flex items-center justify-between p-5 transition hover:border-brand-300">
          <div className="flex items-center gap-3">
            <span className="rounded-lg bg-amber-50 p-2 text-amber-600">
              <ShieldAlert size={18} />
            </span>
            <div>
              <p className="text-sm font-semibold text-ink-800">Open risks & issues</p>
              <p className="text-xs text-ink-500">{stats.open_risks} entries need an owner review</p>
            </div>
          </div>
          <ArrowUpRight size={16} className="text-ink-400" />
        </Link>
        <Link to="/scope-changes" className="card flex items-center justify-between p-5 transition hover:border-brand-300">
          <div className="flex items-center gap-3">
            <span className="rounded-lg bg-violet-50 p-2 text-violet-600">
              <BellRing size={18} />
            </span>
            <div>
              <p className="text-sm font-semibold text-ink-800">Proposed scope changes</p>
              <p className="text-xs text-ink-500">{stats.scope_changes} awaiting a decision</p>
            </div>
          </div>
          <ArrowUpRight size={16} className="text-ink-400" />
        </Link>
        <Link to="/action-items" className="card flex items-center justify-between p-5 transition hover:border-brand-300">
          <div className="flex items-center gap-3">
            <span className="rounded-lg bg-sky-50 p-2 text-sky-600">
              <Clock size={18} />
            </span>
            <div>
              <p className="text-sm font-semibold text-ink-800">Due this week</p>
              <p className="text-xs text-ink-500">{stats.tasks_due_this_week} commitments in the next 7 days</p>
            </div>
          </div>
          <ArrowUpRight size={16} className="text-ink-400" />
        </Link>
      </div>
    </div>
  );
}
