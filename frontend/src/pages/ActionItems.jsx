import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { CheckSquare, Clock, Filter, ListChecks, Quote, Search, ShieldCheck } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, EmptyState, ErrorBanner, Loading, Modal, Notice, PageHeader, StatCard } from "../components/ui";
import Evidence from "../components/Evidence";
import { STATUS_TONE, daysUntil, fmtDate, titleize } from "../lib/format";

const STATUSES = ["todo", "in_progress", "blocked", "done"];

export default function ActionItems() {
  const { user, isManager, isSponsor } = useAuth();
  const { data, loading, error, refresh } = useApi("/action-items");
  const projects = useApi("/projects");
  const [projectFilter, setProjectFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [mineOnly, setMineOnly] = useState(false);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [actionError, setActionError] = useState("");

  const projectName = (id) => (projects.data || []).find((project) => project.id === id)?.name || `Project #${id}`;

  const rows = useMemo(() => {
    let list = data || [];
    if (projectFilter !== "all") list = list.filter((item) => String(item.project_id) === projectFilter);
    if (statusFilter !== "all") list = list.filter((item) => item.status === statusFilter);
    if (mineOnly) list = list.filter((item) => item.owner_user_id === user?.id);
    const term = search.trim().toLowerCase();
    if (term) list = list.filter((item) => item.title.toLowerCase().includes(term));
    return list;
  }, [data, projectFilter, statusFilter, mineOnly, search, user?.id]);

  const counts = useMemo(() => {
    const list = data || [];
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return {
      open: list.filter((item) => item.status !== "done").length,
      overdue: list.filter((item) => item.status !== "done" && item.due_date && new Date(item.due_date) < today).length,
      blocked: list.filter((item) => item.status === "blocked").length,
      done: list.filter((item) => item.status === "done").length,
    };
  }, [data]);

  function canEdit(item) {
    if (isManager) return true;
    return user?.role === "team_member" && item.owner_user_id === user.id;
  }

  async function updateStatus(item, status) {
    setBusyId(item.id);
    setActionError("");
    try {
      await api.patch(`/action-items/${item.id}`, { status });
      refresh();
    } catch (err) {
      setActionError(apiError(err));
    } finally {
      setBusyId(null);
    }
  }

  if (loading) return <Loading label="Loading action items…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Delivery"
        title="Action items"
        description={
          isManager
            ? "Approved commitments with owners and due dates. Items without an owner or date are never given invented values."
            : "Work assigned to you. Update the status as you progress."
        }
        actions={
          <Link to="/review-queue" className="btn-secondary">
            <ShieldCheck size={15} /> Review queue
          </Link>
        }
      />

      <ErrorBanner message={error || actionError} onRetry={refresh} />

      {!isManager && !isSponsor && (
        <Notice tone="blue" className="mb-4">
          You are seeing the action items assigned to you. Only a project manager can change owners or due dates.
        </Notice>
      )}

      <div className="mb-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Open" value={counts.open} icon={ListChecks} />
        <StatCard label="Overdue" value={counts.overdue} icon={Clock} tone={counts.overdue ? "red" : "slate"} />
        <StatCard label="Blocked" value={counts.blocked} icon={Filter} tone={counts.blocked ? "amber" : "slate"} />
        <StatCard label="Completed" value={counts.done} icon={CheckSquare} tone="green" />
      </div>

      <Card>
        <div className="flex flex-col gap-2 border-b border-ink-100 px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <select className="input w-40 py-1.5 text-xs" value={projectFilter} onChange={(event) => setProjectFilter(event.target.value)}>
              <option value="all">All projects</option>
              {(projects.data || []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
            <select className="input w-36 py-1.5 text-xs" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
              <option value="all">All statuses</option>
              {STATUSES.map((status) => (
                <option key={status} value={status}>
                  {titleize(status)}
                </option>
              ))}
            </select>
            {isManager && (
              <label className="flex items-center gap-1.5 text-xs text-ink-600">
                <input type="checkbox" checked={mineOnly} onChange={(event) => setMineOnly(event.target.checked)} />
                Only mine
              </label>
            )}
          </div>
          <div className="relative">
            <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
            <input
              className="input w-full py-1.5 pl-8 text-xs lg:w-64"
              placeholder="Search action items"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
        </div>

        {rows.length === 0 ? (
          <EmptyState
            icon={CheckSquare}
            title="No action items"
            description="Approve an action item draft from a meeting analysis to add work here."
          />
        ) : (
          <div className="overflow-x-auto scroll-thin">
            <table className="min-w-full divide-y divide-ink-100">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">Task</th>
                  <th className="px-4 py-3">Project</th>
                  <th className="px-4 py-3">Owner</th>
                  <th className="px-4 py-3">Due</th>
                  <th className="px-4 py-3">Priority</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Jira</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100 bg-white">
                {rows.map((item) => {
                  const days = daysUntil(item.due_date);
                  const overdue = item.status !== "done" && days !== null && days < 0;
                  return (
                    <tr key={item.id} className="hover:bg-ink-50/60">
                      <td className="px-4 py-3">
                        <p className="max-w-sm text-sm font-medium text-ink-800">{item.title}</p>
                        {item.description && item.description !== item.title && (
                          <p className="mt-0.5 max-w-sm truncate text-xs text-ink-500">{item.description}</p>
                        )}
                        {!item.owner_user_id && (
                          <span className="mt-1 inline-block text-[11px] font-medium text-amber-600">Owner not confirmed</span>
                        )}
                      </td>
                      <td className="table-cell">{projectName(item.project_id)}</td>
                      <td className="table-cell">
                        {item.owner_name ? (
                          <span className="inline-flex items-center gap-1.5">
                            <span className="grid h-6 w-6 place-items-center rounded-full bg-ink-100 text-[10px] font-semibold text-ink-600">
                              {item.owner_name
                                .split(" ")
                                .map((part) => part[0])
                                .slice(0, 2)
                                .join("")}
                            </span>
                            {item.owner_name}
                          </span>
                        ) : (
                          <span className="text-xs text-ink-400">Unassigned</span>
                        )}
                      </td>
                      <td className={`table-cell ${overdue ? "font-semibold text-rose-600" : ""}`}>
                        {fmtDate(item.due_date)}
                        {days !== null && item.status !== "done" && (
                          <span className="ml-1 text-[11px] text-ink-400">
                            ({days < 0 ? `${Math.abs(days)}d late` : days === 0 ? "today" : `in ${days}d`})
                          </span>
                        )}
                      </td>
                      <td className="table-cell">
                        <Badge tone={STATUS_TONE[item.priority] || "slate"}>{titleize(item.priority)}</Badge>
                      </td>
                      <td className="px-4 py-3">
                        <select
                          className="input w-32 py-1 text-xs"
                          value={item.status}
                          disabled={!canEdit(item) || busyId === item.id}
                          onChange={(event) => updateStatus(item, event.target.value)}
                        >
                          {STATUSES.map((status) => (
                            <option key={status} value={status}>
                              {titleize(status)}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="table-cell">
                        {item.jira_issue_key ? (
                          <span className="font-mono text-xs text-ink-600">{item.jira_issue_key}</span>
                        ) : (
                          <span className="text-xs text-ink-400">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          className="rounded-md p-1.5 text-ink-500 hover:bg-ink-100"
                          onClick={() => setSelected(item)}
                          title="View evidence"
                        >
                          <Quote size={15} />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal open={Boolean(selected)} onClose={() => setSelected(null)} title={selected?.title} description="Action item details and transcript evidence">
        {selected && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Badge tone={STATUS_TONE[selected.status] || "slate"}>{titleize(selected.status)}</Badge>
              <Badge tone={STATUS_TONE[selected.priority] || "slate"}>{titleize(selected.priority)} priority</Badge>
              <Badge tone="slate">{selected.due_date ? `Due ${fmtDate(selected.due_date)}` : "No due date"}</Badge>
              {selected.jira_issue_key && <Badge tone="indigo">{selected.jira_issue_key}</Badge>}
              {!selected.owner_confirmed && <Badge tone="amber">Owner unconfirmed</Badge>}
            </div>
            <p className="text-sm text-ink-600">{selected.description}</p>
            <Evidence
              quote={selected.evidence_quote}
              lineIds={selected.evidence_line_ids}
              meetingId={selected.meeting_id}
            />
            <p className="text-xs text-ink-400">
              Approved by a project manager. Source draft #{selected.source_draft_id ?? "—"}.
            </p>
          </div>
        )}
      </Modal>
    </div>
  );
}
