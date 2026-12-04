import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  Clock,
  Github,
  Link2,
  Plus,
  ShieldAlert,
  Sparkles,
  Trash2,
  Users,
} from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import {
  Badge,
  Card,
  CardHeader,
  EmptyState,
  ErrorBanner,
  Field,
  Loading,
  Modal,
  ProgressBar,
  StatCard,
} from "../components/ui";
import { STATUS_TONE, fmtDate, fmtDateTime, titleize } from "../lib/format";

const TABS = [
  { key: "overview", label: "Overview" },
  { key: "work", label: "Action items" },
  { key: "meetings", label: "Meetings" },
  { key: "risks", label: "Risks" },
  { key: "scope", label: "Scope" },
  { key: "integrations", label: "Integrations" },
  { key: "team", label: "Team" },
];

export default function ProjectDetail() {
  const { id } = useParams();
  const { isManager } = useAuth();
  const [tab, setTab] = useState("overview");
  const [addOpen, setAddOpen] = useState(false);
  const [memberId, setMemberId] = useState("");
  const [memberRole, setMemberRole] = useState("contributor");
  const [formError, setFormError] = useState("");

  const project = useApi(`/projects/${id}`);
  const status = useApi(`/projects/${id}/status`);
  const items = useApi(`/action-items?project_id=${id}`);
  const meetings = useApi(`/meetings?project_id=${id}`);
  const risks = useApi(`/risks?project_id=${id}`);
  const scope = useApi(`/scope-changes?project_id=${id}`);
  const issues = useApi(`/integrations/jira/issues?project_id=${id}`);
  const activity = useApi(`/integrations/github/activity?project_id=${id}`);
  const members = useApi(`/projects/${id}/members`);
  const users = useApi("/users");

  if (project.loading) return <Loading label="Loading project…" />;
  if (project.error) return <ErrorBanner message={project.error} onRetry={project.refresh} />;
  const data = project.data;
  const stats = status.data;

  const existingIds = new Set((members.data || []).map((member) => member.user_id));
  const availableUsers = (users.data || []).filter((user) => !existingIds.has(user.id));

  async function addMember(event) {
    event.preventDefault();
    setFormError("");
    try {
      await api.post(`/projects/${id}/members`, { user_id: Number(memberId), project_role: memberRole });
      setAddOpen(false);
      setMemberId("");
      members.refresh();
    } catch (err) {
      setFormError(apiError(err));
    }
  }

  async function removeMember(userId) {
    if (!window.confirm("Remove this member from the project?")) return;
    try {
      await api.delete(`/projects/${id}/members/${userId}`);
      members.refresh();
    } catch (err) {
      window.alert(apiError(err));
    }
  }

  return (
    <div className="space-y-5">
      <Link to="/projects" className="inline-flex items-center gap-1.5 text-sm text-ink-500 hover:text-ink-800">
        <ArrowLeft size={15} /> All projects
      </Link>

      <div className="card p-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-md bg-ink-900 px-2 py-0.5 text-[11px] font-semibold tracking-wide text-white">
                {data.key}
              </span>
              <Badge tone={STATUS_TONE[data.health] || "slate"} dot>
                {titleize(data.health)}
              </Badge>
              <Badge tone="slate">{titleize(data.status)}</Badge>
              {stats && stats.overdue_tasks > 0 && <Badge tone="red">{stats.overdue_tasks} overdue</Badge>}
            </div>
            <h1 className="mt-3 text-2xl font-semibold tracking-tight text-ink-900">{data.name}</h1>
            <p className="mt-1 max-w-3xl text-sm text-ink-500">{data.description}</p>
            <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-ink-500">
              <span className="flex items-center gap-1.5">
                <CalendarDays size={13} /> Started {data.start_date ? fmtDate(data.start_date) : "—"}
              </span>
              <span className="flex items-center gap-1.5">
                <Clock size={13} /> Target {data.target_date ? fmtDate(data.target_date) : "—"}
                {stats?.days_remaining != null && (
                  <span className={stats.days_remaining < 14 ? "font-semibold text-amber-600" : "text-ink-400"}>
                    ({stats.days_remaining}d left)
                  </span>
                )}
              </span>
              {data.jira_project_key && (
                <span className="flex items-center gap-1.5">
                  <Link2 size={13} /> {data.jira_project_key}
                </span>
              )}
              {data.github_repo && (
                <span className="flex items-center gap-1.5">
                  <Github size={13} /> {data.github_repo}
                </span>
              )}
            </div>
          </div>
          <div className="w-full max-w-xs shrink-0">
            <div className="mb-1.5 flex items-center justify-between text-xs text-ink-500">
              <span>Delivery progress</span>
              <span className="font-semibold text-ink-800">{data.progress_percent}%</span>
            </div>
            <ProgressBar value={data.progress_percent} tone={data.health === "critical" ? "red" : data.health === "at_risk" ? "amber" : "green"} />
            <div className="mt-3 flex gap-2">
              <Link to={`/meetings/upload?project=${id}`} className="btn-primary flex-1 text-xs">
                <Sparkles size={14} /> Analyse meeting
              </Link>
              <Link to="/review-queue" className="btn-secondary text-xs">
                Review
              </Link>
            </div>
          </div>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Completed" value={stats?.completed_tasks ?? "—"} icon={CheckCircle2} tone="green" hint={`of ${stats?.total_tasks ?? 0} action items`} />
        <StatCard label="Overdue" value={stats?.overdue_tasks ?? "—"} icon={Clock} tone={stats?.overdue_tasks ? "red" : "slate"} hint="Needs re-planning" />
        <StatCard label="Open risks" value={stats?.open_risks ?? "—"} icon={ShieldAlert} tone="amber" hint="Risk & issue log" />
        <StatCard label="Scope changes" value={stats?.proposed_scope_changes ?? "—"} icon={Sparkles} tone="indigo" hint="Awaiting decision" />
      </div>

      <div className="border-b border-ink-200">
        <nav className="-mb-px flex gap-1 overflow-x-auto scroll-thin">
          {TABS.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setTab(item.key)}
              className={`whitespace-nowrap border-b-2 px-3.5 py-2.5 text-sm font-medium transition ${
                tab === item.key
                  ? "border-brand-600 text-brand-700"
                  : "border-transparent text-ink-500 hover:border-ink-200 hover:text-ink-800"
              }`}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </div>

      {tab === "overview" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader title="Agreed scope" description="The baseline the scope-change agent compares against" />
            <p className="px-5 py-4 text-sm leading-relaxed text-ink-600">
              {data.scope_statement || "No scope statement recorded yet."}
            </p>
          </Card>
          <Card>
            <CardHeader title="Upcoming deadlines" description="Next five commitments" />
            <div className="divide-y divide-ink-100">
              {(stats?.upcoming_deadlines || []).length === 0 ? (
                <p className="px-5 py-4 text-sm text-ink-500">No upcoming deadlines.</p>
              ) : (
                stats.upcoming_deadlines.map((item) => (
                  <div key={item.id} className="flex items-center justify-between gap-3 px-5 py-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink-800">{item.title}</p>
                      <p className="text-xs text-ink-500">{item.owner_name || "Unassigned"}</p>
                    </div>
                    <div className="text-right">
                      <p className="text-xs font-medium text-ink-700">{fmtDate(item.due_date)}</p>
                      <Badge tone={STATUS_TONE[item.status] || "slate"}>{titleize(item.status)}</Badge>
                    </div>
                  </div>
                ))
              )}
            </div>
          </Card>
          <Card className="lg:col-span-2">
            <CardHeader title="Recent meetings" description="Transcripts available for review" action={<Link to="/meetings" className="text-xs font-semibold text-brand-600">All meetings</Link>} />
            <div className="divide-y divide-ink-100">
              {(meetings.data || []).slice(0, 5).map((meeting) => (
                <Link key={meeting.id} to={`/meetings/${meeting.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-ink-50">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-ink-800">{meeting.title}</p>
                    <p className="text-xs text-ink-500">
                      {fmtDateTime(meeting.meeting_date)} · {meeting.line_count} lines
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    {meeting.is_private && <Badge tone="purple">Private</Badge>}
                    <Badge tone={STATUS_TONE[meeting.status] || "slate"}>{titleize(meeting.status)}</Badge>
                  </div>
                </Link>
              ))}
              {(meetings.data || []).length === 0 && <p className="px-5 py-4 text-sm text-ink-500">No meetings yet.</p>}
            </div>
          </Card>
        </div>
      )}

      {tab === "work" && (
        <Card>
          <CardHeader title={`Action items (${(items.data || []).length})`} description="Approved work only" action={<Link to="/action-items" className="text-xs font-semibold text-brand-600">Open action items</Link>} />
          <div className="divide-y divide-ink-100">
            {(items.data || []).length === 0 ? (
              <EmptyState title="No action items yet" description="Approve an action item draft to add work to this project." />
            ) : (
              items.data.map((item) => (
                <div key={item.id} className="flex flex-col gap-1 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-ink-800">{item.title}</p>
                    <p className="text-xs text-ink-500">
                      {item.owner_name || "Unassigned"} · due {fmtDate(item.due_date)} · {item.jira_issue_key || "no Jira link"}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone={STATUS_TONE[item.priority] || "slate"}>{titleize(item.priority)}</Badge>
                    <Badge tone={STATUS_TONE[item.status] || "slate"}>{titleize(item.status)}</Badge>
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      )}

      {tab === "meetings" && (
        <Card>
          <CardHeader title={`Meetings (${(meetings.data || []).length})`} action={<Link to={`/meetings/upload?project=${id}`} className="btn-secondary text-xs"><Plus size={14} /> Add transcript</Link>} />
          <div className="divide-y divide-ink-100">
            {(meetings.data || []).map((meeting) => (
              <Link key={meeting.id} to={`/meetings/${meeting.id}`} className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-ink-50">
                <div>
                  <p className="text-sm font-medium text-ink-800">{meeting.title}</p>
                  <p className="text-xs text-ink-500">
                    {fmtDateTime(meeting.meeting_date)} · {meeting.line_count} lines · {meeting.source}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {meeting.is_private && <Badge tone="purple">Private</Badge>}
                  <Badge tone={STATUS_TONE[meeting.status] || "slate"}>{titleize(meeting.status)}</Badge>
                </div>
              </Link>
            ))}
            {(meetings.data || []).length === 0 && <p className="px-5 py-6 text-sm text-ink-500">No meetings recorded.</p>}
          </div>
        </Card>
      )}

      {tab === "risks" && (
        <div className="grid gap-4 md:grid-cols-2">
          {(risks.data || []).length === 0 && <EmptyState icon={ShieldAlert} title="No risks logged" className="md:col-span-2" />}
          {(risks.data || []).map((risk) => (
            <Card key={risk.id} className="p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <Badge tone="purple">{titleize(risk.kind)}</Badge>
                  <h3 className="mt-2 text-sm font-semibold text-ink-900">{risk.title}</h3>
                  <p className="mt-1 text-xs text-ink-500">{risk.description}</p>
                </div>
                <Badge tone={STATUS_TONE[risk.severity] || "slate"}>{titleize(risk.severity)}</Badge>
              </div>
              <p className="mt-3 border-l-2 border-ink-200 pl-3 text-xs italic text-ink-500">“{risk.evidence_quote}”</p>
            </Card>
          ))}
        </div>
      )}

      {tab === "scope" && (
        <div className="space-y-4">
          {(scope.data || []).length === 0 && <EmptyState icon={Sparkles} title="No scope change requests" />}
          {(scope.data || []).map((change) => (
            <Card key={change.id} className="p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-semibold text-ink-900">{change.title}</h3>
                  <p className="mt-1 text-xs text-ink-500">{change.description}</p>
                </div>
                <div className="flex gap-2">
                  <Badge tone={change.impact_supported ? "green" : "amber"}>
                    {change.impact_supported ? "Impact supported" : "Impact unknown"}
                  </Badge>
                  <Badge tone={STATUS_TONE[change.status] || "slate"}>{titleize(change.status)}</Badge>
                </div>
              </div>
              <p className="mt-3 rounded-lg bg-ink-50 px-3 py-2 text-xs italic text-ink-600">“{change.transcript_quote}”</p>
              <p className="mt-2 text-xs text-ink-600">{change.impact_assessment}</p>
            </Card>
          ))}
        </div>
      )}

      {tab === "integrations" && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader title="Jira issues" description={`${(issues.data || []).length} synced issue(s)`} action={<Link to="/integrations/jira" className="text-xs font-semibold text-brand-600">Open Jira</Link>} />
            <div className="divide-y divide-ink-100">
              {(issues.data || []).slice(0, 8).map((issue) => (
                <div key={issue.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div>
                    <p className="text-sm font-medium text-ink-800">
                      <span className="font-mono text-xs text-ink-500">{issue.issue_key}</span> {issue.summary}
                    </p>
                    <p className="text-xs text-ink-500">{issue.assignee || "Unassigned"} · {issue.activity_count} activity item(s)</p>
                  </div>
                  <Badge tone={STATUS_TONE[issue.status.toLowerCase().replace(" ", "_")] || "slate"}>{issue.status}</Badge>
                </div>
              ))}
              {(issues.data || []).length === 0 && <p className="px-5 py-4 text-sm text-ink-500">No Jira issues synced.</p>}
            </div>
          </Card>
          <Card>
            <CardHeader title="GitHub activity" description={`${(activity.data || []).length} item(s)`} action={<Link to="/integrations/github" className="text-xs font-semibold text-brand-600">Open GitHub</Link>} />
            <div className="divide-y divide-ink-100">
              {(activity.data || []).slice(0, 8).map((item) => (
                <div key={item.id} className="px-5 py-3">
                  <p className="text-sm font-medium text-ink-800">{item.title}</p>
                  <p className="text-xs text-ink-500">
                    {item.kind.replace("_", " ")} · {item.author || "unknown"} · {item.matched_jira_key || "unmatched"}{" "}
                    <Badge tone={STATUS_TONE[item.match_status] || "slate"}>{item.match_status}</Badge>
                  </p>
                </div>
              ))}
              {(activity.data || []).length === 0 && <p className="px-5 py-4 text-sm text-ink-500">No GitHub activity synced.</p>}
            </div>
          </Card>
        </div>
      )}

      {tab === "team" && (
        <Card>
          <CardHeader
            title="Project team"
            description="Owners can only be assigned from project members"
            action={
              isManager ? (
                <button type="button" className="btn-secondary text-xs" onClick={() => setAddOpen(true)}>
                  <Plus size={14} /> Add member
                </button>
              ) : null
            }
          />
          <div className="divide-y divide-ink-100">
            {(members.data || []).map((member) => (
              <div key={member.id} className="flex items-center justify-between gap-3 px-5 py-3">
                <div className="flex items-center gap-3">
                  <span className="grid h-8 w-8 place-items-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">
                    {member.user.full_name
                      .split(" ")
                      .map((part) => part[0])
                      .slice(0, 2)
                      .join("")}
                  </span>
                  <div>
                    <p className="text-sm font-medium text-ink-800">{member.user.full_name}</p>
                    <p className="text-xs text-ink-500">
                      {member.user.email} · {member.user.title || titleize(member.user.role)}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone="indigo">{titleize(member.project_role)}</Badge>
                  {isManager && member.user_id !== data.owner_id && (
                    <button
                      type="button"
                      onClick={() => removeMember(member.user_id)}
                      className="rounded-md p-1.5 text-ink-400 hover:bg-rose-50 hover:text-rose-600"
                      title="Remove from project"
                    >
                      <Trash2 size={14} />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      <Modal
        open={addOpen}
        onClose={() => setAddOpen(false)}
        title="Add project member"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setAddOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="member-form" className="btn-primary">
              Add member
            </button>
          </>
        }
      >
        <form id="member-form" onSubmit={addMember} className="space-y-4">
          <Field label="Team member">
            <select className="input" required value={memberId} onChange={(event) => setMemberId(event.target.value)}>
              <option value="">Select a person…</option>
              {availableUsers.map((user) => (
                <option key={user.id} value={user.id}>
                  {user.full_name} — {user.email}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Project role">
            <select className="input" value={memberRole} onChange={(event) => setMemberRole(event.target.value)}>
              <option value="contributor">Contributor</option>
              <option value="manager">Manager</option>
              <option value="sponsor">Sponsor</option>
              <option value="reviewer">Reviewer</option>
            </select>
          </Field>
          {formError && <p className="text-sm text-rose-600">{formError}</p>}
        </form>
      </Modal>
    </div>
  );
}
