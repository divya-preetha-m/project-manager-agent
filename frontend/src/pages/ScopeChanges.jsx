import { useMemo, useState } from "react";
import { CheckCircle2, GitPullRequest, Info, Scale, XCircle } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, EmptyState, ErrorBanner, Loading, Notice, PageHeader, StatCard } from "../components/ui";
import Evidence from "../components/Evidence";
import { STATUS_TONE, fmtDate, titleize } from "../lib/format";

export default function ScopeChanges() {
  const { isManager } = useAuth();
  const { data, loading, error, refresh } = useApi("/scope-changes");
  const projects = useApi("/projects");
  const [projectFilter, setProjectFilter] = useState("all");
  const [decisionFilter, setDecisionFilter] = useState("all");
  const [busyId, setBusyId] = useState(null);
  const [actionError, setActionError] = useState("");

  const rows = useMemo(() => {
    let list = data || [];
    if (projectFilter !== "all") list = list.filter((change) => String(change.project_id) === projectFilter);
    if (decisionFilter !== "all") list = list.filter((change) => change.status === decisionFilter);
    return list;
  }, [data, projectFilter, decisionFilter]);

  const stats = useMemo(() => {
    const list = data || [];
    return {
      proposed: list.filter((change) => change.status === "proposed").length,
      approved: list.filter((change) => change.status === "approved").length,
      rejected: list.filter((change) => change.status === "rejected").length,
      unsupported: list.filter((change) => !change.impact_supported).length,
    };
  }, [data]);

  async function decide(change, decision) {
    setBusyId(change.id);
    setActionError("");
    try {
      await api.post(`/scope-changes/${change.id}/decide`, { decision });
      refresh();
    } catch (err) {
      setActionError(apiError(err));
    } finally {
      setBusyId(null);
    }
  }

  if (loading) return <Loading label="Loading scope change requests…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Scope control"
        title="Scope change requests"
        description="Requests detected by comparing the meeting against the agreed scope. The transcript quotation is always preserved."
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
            <select className="input w-40" value={decisionFilter} onChange={(event) => setDecisionFilter(event.target.value)}>
              <option value="all">All decisions</option>
              <option value="proposed">Proposed</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
            </select>
          </>
        }
      />

      <ErrorBanner message={error || actionError} onRetry={refresh} />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Proposed" value={stats.proposed} icon={GitPullRequest} tone="amber" hint="Awaiting a decision" />
        <StatCard label="Approved" value={stats.approved} icon={CheckCircle2} tone="green" hint="Accepted by a PM" />
        <StatCard label="Rejected" value={stats.rejected} icon={XCircle} tone="slate" hint="Not taken forward" />
        <StatCard
          label="Impact unknown"
          value={stats.unsupported}
          icon={Scale}
          tone={stats.unsupported ? "blue" : "slate"}
          hint="No effort data in transcript"
        />
      </div>

      <Notice tone="blue" icon={Info} className="mb-4">
        No impact estimate is invented. When the transcript contains no effort, budget or schedule information, the request is
        marked <span className="font-semibold">Impact unknown</span> and the delivery team must estimate it.
      </Notice>

      {rows.length === 0 ? (
        <EmptyState
          icon={GitPullRequest}
          title="No scope change requests"
          description="Approve a scope change draft from a meeting to log it here for a decision."
        />
      ) : (
        <div className="space-y-4">
          {rows.map((change) => (
            <Card key={change.id} className="p-5">
              <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={STATUS_TONE[change.status] || "slate"}>{titleize(change.status)}</Badge>
                    <Badge tone={change.impact_supported ? "green" : "amber"}>
                      {change.impact_supported ? "Impact supported by transcript" : "Impact unknown"}
                    </Badge>
                    <span className="text-[11px] text-ink-400">
                      Project #{" "}
                      {(projects.data || []).find((project) => project.id === change.project_id)?.name || change.project_id}
                    </span>
                  </div>
                  <h3 className="mt-2 text-sm font-semibold text-ink-900">{change.title}</h3>
                  <p className="mt-1 text-sm text-ink-600">{change.description}</p>
                </div>

                {isManager && change.status === "proposed" && (
                  <div className="flex shrink-0 gap-2">
                    <button
                      type="button"
                      className="btn-success text-xs"
                      disabled={busyId === change.id}
                      onClick={() => decide(change, "approved")}
                    >
                      <CheckCircle2 size={14} /> Approve
                    </button>
                    <button
                      type="button"
                      className="btn-secondary text-xs"
                      disabled={busyId === change.id}
                      onClick={() => decide(change, "rejected")}
                    >
                      <XCircle size={14} /> Reject
                    </button>
                  </div>
                )}
              </div>

              <div className="mt-4 grid gap-3 lg:grid-cols-2">
                <div>
                  <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Transcript quotation</p>
                  <p className="rounded-lg bg-ink-50 px-3 py-2 text-sm italic text-ink-700">“{change.transcript_quote}”</p>
                </div>
                <div>
                  <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Impact assessment</p>
                  <p className="rounded-lg bg-ink-50 px-3 py-2 text-sm text-ink-700">{change.impact_assessment}</p>
                </div>
              </div>

              <div className="mt-3">
                <Evidence
                  quote={change.transcript_quote}
                  lineIds={change.evidence_line_ids}
                  meetingId={change.meeting_id}
                  compact
                />
              </div>

              {change.decided_at && (
                <p className="mt-3 text-[11px] text-ink-400">
                  Decision recorded {fmtDate(change.decided_at)} by user #{change.decided_by}
                </p>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
