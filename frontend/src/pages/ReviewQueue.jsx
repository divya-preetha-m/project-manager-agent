import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Inbox,
  Pencil,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  XCircle,
} from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import {
  Badge,
  Card,
  ConfidenceMeter,
  EmptyState,
  ErrorBanner,
  Field,
  Loading,
  Modal,
  Notice,
  PageHeader,
} from "../components/ui";
import Evidence from "../components/Evidence";
import { STATUS_TONE, fmtDateTime, titleize } from "../lib/format";

const VIEWS = {
  needs: { label: "Needs review", statuses: "pending,edited,failed" },
  approved: { label: "Approved", statuses: "approved" },
  rejected: { label: "Rejected", statuses: "rejected" },
  all: { label: "All drafts", statuses: "" },
};

const EDIT_FIELDS = {
  action_item: [
    { key: "title", label: "Title", type: "text" },
    { key: "description", label: "Description", type: "textarea" },
    { key: "owner_user_id", label: "Owner", type: "owner" },
    { key: "due_date", label: "Due date", type: "date" },
    { key: "priority", label: "Priority", type: "select", options: ["low", "medium", "high"] },
    { key: "jira_issue_key", label: "Jira issue key", type: "text" },
  ],
  risk: [
    { key: "title", label: "Title", type: "text" },
    { key: "description", label: "Description", type: "textarea" },
    { key: "kind", label: "Kind", type: "select", options: ["risk", "assumption", "issue", "dependency"] },
    { key: "severity", label: "Severity", type: "select", options: ["low", "medium", "high", "critical"] },
    { key: "likelihood", label: "Likelihood", type: "select", options: ["low", "medium", "high"] },
  ],
  scope_change: [
    { key: "title", label: "Title", type: "text" },
    { key: "description", label: "Description", type: "textarea" },
    { key: "impact_assessment", label: "Impact assessment", type: "textarea" },
  ],
  decision: [
    { key: "text", label: "Decision", type: "textarea" },
    { key: "rationale", label: "Rationale", type: "textarea" },
  ],
  meeting_summary: [{ key: "summary", label: "Summary", type: "textarea" }],
  jira_status: [
    { key: "proposed_status", label: "Proposed status", type: "text" },
    { key: "rationale", label: "Rationale", type: "textarea" },
  ],
  project_status: [{ key: "summary", label: "Status summary", type: "textarea" }],
};

function DraftFields({ draft }) {
  const p = draft.payload || {};
  const rows =
    {
      meeting_summary: [
        ["Summary", p.summary],
        ["Discussion points", (p.discussion_points || []).join(" · ")],
        ["Speakers", (p.speakers || []).join(", ")],
      ],
      decision: [
        ["Decision", p.text],
        ["Rationale", p.rationale],
      ],
      action_item: [
        ["Owner", p.owner_name || "Not stated"],
        ["Owner confirmed", p.owner_confirmed ? "Yes" : "No — must be confirmed"],
        ["Due date", p.due_date || "Not stated"],
        ["Due date source", p.due_date_source],
        ["Priority", p.priority],
        ["Jira", p.jira_issue_key || "No confident link"],
        ["Description", p.description],
      ],
      risk: [
        ["Kind", p.kind],
        ["Severity", p.severity],
        ["Likelihood", p.likelihood],
        ["Description", p.description],
      ],
      scope_change: [
        ["Description", p.description],
        ["Transcript quote", p.transcript_quote],
        ["Impact", p.impact_assessment],
        ["Impact supported", p.impact_supported ? "Yes" : "No"],
      ],
      jira_status: [
        ["Issue", p.issue_key],
        ["Current status", p.current_status],
        ["Proposed status", p.proposed_status],
        ["Rationale", p.rationale],
        ["Supporting activity", (p.supporting_activity || []).join("\n")],
        ["Mismatch detected", p.mismatch ? "Yes" : "No"],
      ],
      project_status: [
        ["Health", p.health],
        ["Progress", `${p.progress_percent}%`],
        ["Tasks", `${p.completed_tasks}/${p.total_tasks}`],
        ["Overdue", p.overdue_tasks],
        ["Summary", p.summary],
        ["Recommendations", (p.recommendations || []).join("\n")],
      ],
    }[draft.draft_type] || Object.entries(p).map(([key, value]) => [key, String(value)]);

  return (
    <div className="space-y-3">
      {draft.draft_type === "project_status" && p.sponsor_report && (
        <div className="rounded-lg border border-ink-200 bg-ink-50 p-3">
          <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ink-500">Sponsor report preview</p>
          <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-ink-700">{p.sponsor_report}</pre>
        </div>
      )}
      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
        {rows
          .filter(([, value]) => value !== undefined && value !== null && value !== "" && value !== "undefined")
          .map(([label, value]) => (
            <div key={label} className={String(value).length > 80 ? "sm:col-span-2" : ""}>
              <dt className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">{label}</dt>
              <dd className="mt-0.5 whitespace-pre-wrap text-sm text-ink-700">{String(value)}</dd>
            </div>
          ))}
      </dl>
    </div>
  );
}

export default function ReviewQueue() {
  const { isManager } = useAuth();
  const [view, setView] = useState("needs");
  const [projectFilter, setProjectFilter] = useState("all");
  const [selectedId, setSelectedId] = useState(null);
  const [checked, setChecked] = useState([]);
  const [editing, setEditing] = useState(false);
  const [editPayload, setEditPayload] = useState({});
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectNote, setRejectNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const [success, setSuccess] = useState("");

  const projects = useApi("/projects");
  const users = useApi("/users");
  const statusQuery = VIEWS[view].statuses;
  const list = useApi(`/drafts${statusQuery ? `?status=${statusQuery}` : ""}`);
  const detail = useApi(selectedId ? `/drafts/${selectedId}` : null);

  const drafts = useMemo(() => {
    let rows = list.data || [];
    if (projectFilter !== "all") rows = rows.filter((draft) => String(draft.project_id) === projectFilter);
    return rows;
  }, [list.data, projectFilter]);

  useEffect(() => {
    if (!selectedId && drafts.length) setSelectedId(drafts[0].id);
    if (selectedId && !drafts.some((draft) => draft.id === selectedId) && drafts.length) {
      setSelectedId(drafts[0].id);
    }
  }, [drafts, selectedId]);

  useEffect(() => {
    setEditing(false);
    setEditPayload(detail.data?.payload || {});
    setActionError("");
    setSuccess("");
  }, [detail.data?.id]);

  const projectName = (id) => (projects.data || []).find((project) => project.id === id)?.name || `Project #${id}`;
  const userName = (id) => (users.data || []).find((user) => user.id === id)?.full_name || `User #${id}`;
  const members = useApi(detail.data ? `/projects/${detail.data.project_id}/members` : null);
  const draft = detail.data;

  async function approve(id, note) {
    setBusy(true);
    setActionError("");
    setSuccess("");
    try {
      const { data } = await api.post(`/drafts/${id}/approve`, note ? { note } : {});
      setSuccess(`Approved. Applied as ${data.applied_entity_type?.replace("_", " ") || "record"} #${data.applied_entity_id}.`);
      await list.refresh();
      await detail.refresh();
    } catch (err) {
      setActionError(apiError(err));
      await list.refresh();
      await detail.refresh();
    } finally {
      setBusy(false);
    }
  }

  async function reject() {
    setBusy(true);
    setActionError("");
    try {
      await api.post(`/drafts/${selectedId}/reject`, { note: rejectNote || null });
      setRejectOpen(false);
      setRejectNote("");
      setSuccess("Rejected. Nothing was written to Jira and no notification was sent.");
      await list.refresh();
      await detail.refresh();
    } catch (err) {
      setActionError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function retry() {
    setBusy(true);
    setActionError("");
    try {
      await api.post(`/drafts/${selectedId}/retry`);
      setSuccess("Retry succeeded. The change was applied once — duplicates are prevented.");
      await list.refresh();
      await detail.refresh();
    } catch (err) {
      setActionError(apiError(err));
      await detail.refresh();
    } finally {
      setBusy(false);
    }
  }

  async function saveEdit(event) {
    event.preventDefault();
    setBusy(true);
    setActionError("");
    try {
      const payload = { ...editPayload };
      if ("owner_user_id" in payload) {
        payload.owner_user_id = payload.owner_user_id === "" || payload.owner_user_id === null ? null : Number(payload.owner_user_id);
      }
      await api.patch(`/drafts/${selectedId}`, { payload });
      setEditing(false);
      setSuccess("Draft updated. Review the evidence and approve when ready.");
      await list.refresh();
      await detail.refresh();
    } catch (err) {
      setActionError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function bulkApprove() {
    if (!checked.length) return;
    setBusy(true);
    setActionError("");
    try {
      const { data } = await api.post("/drafts/bulk", { draft_ids: checked, action: "approve" });
      setSuccess(`Bulk review complete: ${data.approved} approved, ${data.rejected} rejected.`);
      setChecked([]);
      await list.refresh();
      await detail.refresh();
    } catch (err) {
      setActionError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  if (!isManager) {
    return <ErrorBanner message="The review queue is available to project managers and admins only." />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Human in the loop"
        title="Review & approval queue"
        description="Every AI draft must be reviewed with its transcript evidence. Approving applies the change once; rejecting discards it."
        actions={
          <>
            <select className="input w-44" value={projectFilter} onChange={(event) => setProjectFilter(event.target.value)}>
              <option value="all">All projects</option>
              {(projects.data || []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
            {checked.length > 0 && (
              <button type="button" className="btn-success" onClick={bulkApprove} disabled={busy}>
                <CheckCircle2 size={15} /> Approve {checked.length} selected
              </button>
            )}
          </>
        }
      />

      <Notice tone="amber" icon={ShieldCheck} className="mb-4">
        <span className="font-semibold">Approval gate.</span> Nothing is written to Jira and no one is notified until a project
        manager approves a draft. The approver, timestamp and before/after values are recorded in the change history.
      </Notice>

      <ErrorBanner message={list.error || actionError} onRetry={list.refresh} />
      {success && (
        <div className="mb-4 flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <CheckCircle2 size={16} /> {success}
        </div>
      )}

      <div className="mb-4 flex flex-wrap gap-1.5">
        {Object.entries(VIEWS).map(([key, config]) => (
          <button
            key={key}
            type="button"
            onClick={() => {
              setView(key);
              setSelectedId(null);
              setChecked([]);
            }}
            className={`rounded-full px-3 py-1 text-xs font-medium ${
              view === key ? "bg-ink-900 text-white" : "bg-white text-ink-600 ring-1 ring-ink-200 hover:bg-ink-50"
            }`}
          >
            {config.label}
          </button>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-[380px_1fr]">
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-ink-100 px-4 py-3">
            <h3 className="text-sm font-semibold text-ink-900">Drafts ({drafts.length})</h3>
            <button type="button" onClick={list.refresh} className="rounded-md p-1.5 text-ink-400 hover:bg-ink-100" title="Refresh">
              <RefreshCw size={14} />
            </button>
          </div>
          {list.loading ? (
            <Loading label="Loading drafts…" />
          ) : drafts.length === 0 ? (
            <EmptyState icon={Inbox} title="Queue is clear" description="No drafts match this view." />
          ) : (
            <div className="max-h-[680px] divide-y divide-ink-100 overflow-y-auto scroll-thin">
              {drafts.map((item) => {
                const selectable = ["pending", "edited"].includes(item.status);
                return (
                  <div
                    key={item.id}
                    className={`flex gap-2 px-4 py-3 transition ${
                      selectedId === item.id ? "bg-brand-50/60" : "hover:bg-ink-50"
                    }`}
                  >
                    {selectable && (
                      <input
                        type="checkbox"
                        className="mt-1"
                        checked={checked.includes(item.id)}
                        onChange={(event) =>
                          setChecked((current) =>
                            event.target.checked ? [...current, item.id] : current.filter((id) => id !== item.id)
                          )
                        }
                      />
                    )}
                    <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setSelectedId(item.id)}>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge tone="indigo">{titleize(item.draft_type)}</Badge>
                        <Badge tone={STATUS_TONE[item.status] || "slate"}>{titleize(item.status)}</Badge>
                      </div>
                      <p className="mt-1 line-clamp-2 text-sm font-medium text-ink-800">{item.title}</p>
                      <p className="mt-0.5 text-[11px] text-ink-500">
                        {projectName(item.project_id)} · {Math.round(item.confidence * 100)}% confidence
                      </p>
                      {item.status === "failed" && (
                        <p className="mt-1 flex items-center gap-1 text-[11px] text-rose-600">
                          <AlertTriangle size={11} /> Integration failure — retry available
                        </p>
                      )}
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </Card>

        <Card className="min-h-[400px]">
          {!selectedId ? (
            <EmptyState icon={Inbox} title="Select a draft" description="Choose a draft on the left to review its evidence." />
          ) : detail.loading || !draft ? (
            <Loading label="Loading draft…" />
          ) : (
            <>
              <div className="border-b border-ink-100 px-5 py-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="indigo">{titleize(draft.draft_type)}</Badge>
                      <Badge tone={STATUS_TONE[draft.status] || "slate"}>{titleize(draft.status)}</Badge>
                      <ConfidenceMeter value={draft.confidence} />
                    </div>
                    <h2 className="mt-2 text-lg font-semibold tracking-tight text-ink-900">{draft.title}</h2>
                    <p className="mt-0.5 text-xs text-ink-500">
                      {projectName(draft.project_id)} · agent {draft.agent} · engine {draft.analysis_engine || "—"} ·{" "}
                      {fmtDateTime(draft.created_at)}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {["pending", "edited"].includes(draft.status) && (
                      <>
                        <button type="button" className="btn-secondary text-xs" onClick={() => setEditing((value) => !value)}>
                          <Pencil size={14} /> {editing ? "Close editor" : "Edit"}
                        </button>
                        <button type="button" className="btn-secondary text-xs" onClick={() => setRejectOpen(true)} disabled={busy}>
                          <XCircle size={14} /> Reject
                        </button>
                        <button type="button" className="btn-success text-xs" onClick={() => approve(draft.id)} disabled={busy}>
                          <CheckCircle2 size={14} /> {busy ? "Applying…" : "Approve & apply"}
                        </button>
                      </>
                    )}
                    {draft.status === "failed" && (
                      <button type="button" className="btn-primary text-xs" onClick={retry} disabled={busy}>
                        <RefreshCw size={14} /> Retry integration
                      </button>
                    )}
                  </div>
                </div>

                {draft.status === "failed" && draft.error && (
                  <div className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
                    <span className="font-semibold">Last apply failed:</span> {draft.error}
                  </div>
                )}
              </div>

              <div className="space-y-5 px-5 py-4">
                {editing ? (
                  <form onSubmit={saveEdit} className="space-y-3 rounded-lg border border-ink-200 bg-ink-50/50 p-4">
                    <div className="grid gap-3 sm:grid-cols-2">
                      {(EDIT_FIELDS[draft.draft_type] || []).map((field) => (
                        <Field
                          key={field.key}
                          label={field.label}
                          className={field.type === "textarea" ? "sm:col-span-2" : ""}
                        >
                          {field.type === "textarea" ? (
                            <textarea
                              className="input min-h-[80px]"
                              value={editPayload[field.key] ?? ""}
                              onChange={(event) => setEditPayload({ ...editPayload, [field.key]: event.target.value })}
                            />
                          ) : field.type === "select" ? (
                            <select
                              className="input"
                              value={editPayload[field.key] ?? ""}
                              onChange={(event) => setEditPayload({ ...editPayload, [field.key]: event.target.value })}
                            >
                              {field.options.map((option) => (
                                <option key={option} value={option}>
                                  {titleize(option)}
                                </option>
                              ))}
                            </select>
                          ) : field.type === "owner" ? (
                            <select
                              className="input"
                              value={editPayload[field.key] ?? ""}
                              onChange={(event) => setEditPayload({ ...editPayload, [field.key]: event.target.value })}
                            >
                              <option value="">No confirmed owner</option>
                              {(members.data || []).map((member) => (
                                <option key={member.user_id} value={member.user_id}>
                                  {member.user.full_name}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <input
                              type={field.type === "date" ? "date" : "text"}
                              className="input"
                              value={editPayload[field.key] ?? ""}
                              onChange={(event) => setEditPayload({ ...editPayload, [field.key]: event.target.value })}
                            />
                          )}
                        </Field>
                      ))}
                    </div>
                    <div className="flex justify-end gap-2">
                      <button type="button" className="btn-secondary text-xs" onClick={() => setEditing(false)}>
                        Cancel
                      </button>
                      <button type="submit" className="btn-primary text-xs" disabled={busy}>
                        Save changes
                      </button>
                    </div>
                  </form>
                ) : (
                  <DraftFields draft={draft} />
                )}

                <div>
                  <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Evidence</p>
                  <Evidence
                    quote={draft.evidence_quote || draft.payload?.evidence_quote}
                    lineIds={draft.evidence_line_ids || draft.payload?.evidence_line_ids}
                    meetingId={draft.meeting_id}
                  />
                </div>

                {draft.validation_notes?.length > 0 && (
                  <div>
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Validation notes</p>
                    <ul className="space-y-1">
                      {draft.validation_notes.map((note) => (
                        <li key={note} className="flex items-start gap-1.5 text-xs text-ink-600">
                          <Sparkles size={12} className="mt-0.5 shrink-0 text-brand-500" /> {note}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="grid gap-4 border-t border-ink-100 pt-4 sm:grid-cols-2">
                  <div>
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Approval trail</p>
                    {(draft.approvals || []).length === 0 ? (
                      <p className="text-xs text-ink-400">No decision recorded yet.</p>
                    ) : (
                      <ol className="space-y-2">
                        {draft.approvals.map((record) => (
                          <li key={record.id} className="text-xs text-ink-600">
                            <span className="font-semibold text-ink-800">{titleize(record.action)}</span> by{" "}
                            {userName(record.approver_id)} · {fmtDateTime(record.created_at)}
                            {record.note && <span className="block text-ink-500">“{record.note}”</span>}
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>
                  <div>
                    <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Change history</p>
                    {(draft.history || []).length === 0 ? (
                      <p className="text-xs text-ink-400">Nothing applied yet.</p>
                    ) : (
                      <ul className="space-y-2">
                        {draft.history.slice(-4).map((entry) => (
                          <li key={entry.id} className="text-xs text-ink-600">
                            <span className="font-semibold text-ink-800">{titleize(entry.action)}</span>
                            <span className="block text-ink-500">{entry.summary}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>

                {draft.status === "approved" && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
                    Applied as {draft.applied_entity_type?.replace("_", " ")} #{draft.applied_entity_id}. Re-approving this draft
                    is idempotent and will not create a duplicate.
                  </div>
                )}
              </div>
            </>
          )}
        </Card>
      </div>

      <Modal
        open={rejectOpen}
        onClose={() => setRejectOpen(false)}
        title="Reject this draft?"
        description="Nothing is written to Jira and no one is notified. The rejection and your reason stay in the audit history."
        width="max-w-lg"
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setRejectOpen(false)}>
              Cancel
            </button>
            <button type="button" className="btn-danger" onClick={reject} disabled={busy}>
              {busy ? "Rejecting…" : "Reject draft"}
            </button>
          </>
        }
      >
        <Field label="Reason (optional)">
          <textarea
            className="input min-h-[90px]"
            placeholder="Why is this draft not acceptable?"
            value={rejectNote}
            onChange={(event) => setRejectNote(event.target.value)}
          />
        </Field>
      </Modal>
    </div>
  );
}
