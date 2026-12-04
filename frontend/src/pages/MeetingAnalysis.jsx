import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Inbox,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  XCircle,
} from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, CardHeader, ConfidenceMeter, EmptyState, ErrorBanner, Loading, Notice, PageHeader } from "../components/ui";
import Evidence from "../components/Evidence";
import { fmtDateTime, titleize } from "../lib/format";

const TYPES = [
  "meeting_summary",
  "decision",
  "action_item",
  "risk",
  "scope_change",
  "jira_status",
  "project_status",
];

function PayloadPreview({ draft }) {
  const p = draft.payload || {};
  if (draft.draft_type === "meeting_summary") {
    return (
      <div className="space-y-2">
        <p className="text-sm leading-relaxed text-ink-700">{p.summary}</p>
        {p.discussion_points?.length > 0 && (
          <ul className="list-disc space-y-1 pl-5 text-xs text-ink-600">
            {p.discussion_points.slice(0, 4).map((point) => (
              <li key={point}>{point}</li>
            ))}
          </ul>
        )}
      </div>
    );
  }
  if (draft.draft_type === "project_status") {
    return (
      <div className="space-y-2">
        <div className="flex flex-wrap gap-2">
          <Badge tone="indigo">{p.progress_percent}% complete</Badge>
          <Badge tone="slate">{p.completed_tasks}/{p.total_tasks} tasks</Badge>
          <Badge tone={p.overdue_tasks ? "red" : "green"}>{p.overdue_tasks} overdue</Badge>
        </div>
        <p className="text-sm text-ink-700">{p.summary}</p>
      </div>
    );
  }
  const fields = {
    decision: [
      ["Decision", p.text],
      ["Rationale", p.rationale],
    ],
    action_item: [
      ["Owner", p.owner_name || "Not stated"],
      ["Due date", p.due_date || "Not stated"],
      ["Priority", p.priority],
      ["Jira", p.jira_issue_key || "No confident link"],
    ],
    risk: [
      ["Kind", p.kind],
      ["Severity", p.severity],
      ["Likelihood", p.likelihood],
    ],
    scope_change: [
      ["Impact supported", p.impact_supported ? "Yes" : "No"],
      ["Impact", p.impact_assessment],
    ],
    jira_status: [
      ["Issue", p.issue_key],
      ["Current", p.current_status || "—"],
      ["Proposed", p.proposed_status],
      ["Rationale", p.rationale],
    ],
  }[draft.draft_type] || [];

  return (
    <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
      {fields
        .filter(([, value]) => value)
        .map(([label, value]) => (
          <div key={label}>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">{label}</dt>
            <dd className="mt-0.5 text-ink-700">{value}</dd>
          </div>
        ))}
    </dl>
  );
}

export default function MeetingAnalysis() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { isManager } = useAuth();
  const { data, loading, error, refresh } = useApi(`/meetings/${id}/analysis`);
  const [type, setType] = useState("all");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  const drafts = data?.drafts || [];
  const counts = useMemo(() => {
    const result = { all: drafts.length };
    for (const draft of drafts) result[draft.draft_type] = (result[draft.draft_type] || 0) + 1;
    return result;
  }, [drafts]);
  const visible = type === "all" ? drafts : drafts.filter((draft) => draft.draft_type === type);

  async function runAnalysis() {
    setBusy(true);
    setActionError("");
    try {
      await api.post(`/meetings/${id}/analyze`, {});
      refresh();
    } catch (err) {
      setActionError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Loading label="Loading analysis…" />;
  if (error) return <ErrorBanner message={error} onRetry={refresh} />;
  const meeting = data.meeting;

  return (
    <div>
      <Link to={`/meetings/${id}`} className="mb-4 inline-flex items-center gap-1.5 text-sm text-ink-500 hover:text-ink-800">
        <ArrowLeft size={15} /> Back to transcript
      </Link>

      <PageHeader
        eyebrow="AI meeting analysis"
        title={meeting.title}
        description={`${fmtDateTime(meeting.meeting_date)} · ${meeting.line_count} lines · engine: ${data.engine || "not run"}`}
        actions={
          <>
            {isManager && (
              <button type="button" className="btn-secondary" onClick={runAnalysis} disabled={busy}>
                <RefreshCw size={15} className={busy ? "animate-spin" : ""} /> {busy ? "Running…" : "Re-run analysis"}
              </button>
            )}
            <Link to="/review-queue" className="btn-primary">
              <Inbox size={15} /> Review queue
            </Link>
          </>
        }
      />

      <ErrorBanner message={actionError} />

      {drafts.length === 0 ? (
        <EmptyState
          icon={Sparkles}
          title="No analysis yet"
          description="Run the six agents to produce evidence-linked drafts. Nothing is written to Jira until each draft is approved."
          action={
            isManager ? (
              <button type="button" className="btn-primary" onClick={runAnalysis} disabled={busy}>
                <Sparkles size={15} /> {busy ? "Running agents…" : "Run AI analysis"}
              </button>
            ) : null
          }
        />
      ) : (
        <div className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wide text-ink-500">Drafts for this meeting</p>
              <p className="mt-1 text-2xl font-semibold text-ink-900">{drafts.length}</p>
            </Card>
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wide text-ink-500">Evidence-backed drafts</p>
              <p className="mt-1 flex items-center gap-2 text-2xl font-semibold text-ink-900">
                {
                  drafts.filter(
                    (draft) => (draft.evidence_line_ids || draft.payload?.evidence_line_ids || []).length > 0
                  ).length
                }
                <ShieldCheck size={18} className="text-emerald-500" />
              </p>
              <p className="mt-0.5 text-[11px] text-ink-400">Quote verified in transcript</p>
            </Card>
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wide text-ink-500">Awaiting approval</p>
              <p className="mt-1 text-2xl font-semibold text-ink-900">{drafts.filter((d) => d.status === "pending").length}</p>
            </Card>
            <Card className="p-4">
              <p className="text-[11px] uppercase tracking-wide text-ink-500">Engine</p>
              <p className="mt-1 truncate text-sm font-semibold text-ink-800">{data.engine || "—"}</p>
              <p className="text-[11px] text-ink-500">LangGraph orchestration</p>
            </Card>
          </div>

          {meeting.is_private && (
            <Notice tone="amber" icon={AlertTriangle}>
              This meeting is private. No analysis is performed and no transcript content is sent to a model provider.
            </Notice>
          )}

          <div className="flex flex-wrap gap-1.5">
            <button
              type="button"
              onClick={() => setType("all")}
              className={`rounded-full px-3 py-1 text-xs font-medium ${
                type === "all" ? "bg-ink-900 text-white" : "bg-white text-ink-600 ring-1 ring-ink-200 hover:bg-ink-50"
              }`}
            >
              All ({counts.all})
            </button>
            {TYPES.filter((item) => counts[item]).map((item) => (
              <button
                key={item}
                type="button"
                onClick={() => setType(item)}
                className={`rounded-full px-3 py-1 text-xs font-medium ${
                  type === item ? "bg-ink-900 text-white" : "bg-white text-ink-600 ring-1 ring-ink-200 hover:bg-ink-50"
                }`}
              >
                {titleize(item)} ({counts[item]})
              </button>
            ))}
          </div>

          <div className="space-y-3">
            {visible.map((draft) => (
              <Card key={draft.id} className="p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="indigo">{titleize(draft.draft_type)}</Badge>
                      <Badge tone={draft.status === "pending" ? "amber" : draft.status === "approved" ? "green" : "slate"}>
                        {titleize(draft.status)}
                      </Badge>
                      <ConfidenceMeter value={draft.confidence} />
                    </div>
                    <h3 className="mt-2 text-sm font-semibold text-ink-900">{draft.title}</h3>
                  </div>
                  <Link to="/review-queue" className="btn-secondary text-xs">
                    Review <ArrowRight size={13} />
                  </Link>
                </div>

                <div className="mt-3">
                  <PayloadPreview draft={draft} />
                </div>

                <div className="mt-3">
                  <Evidence
                    quote={draft.evidence_quote || draft.payload?.evidence_quote}
                    lineIds={draft.evidence_line_ids || draft.payload?.evidence_line_ids}
                    meetingId={draft.meeting_id}
                    compact
                  />
                </div>

                {draft.validation_notes?.length > 0 && (
                  <ul className="mt-3 space-y-1">
                    {draft.validation_notes.map((note) => (
                      <li key={note} className="flex items-start gap-1.5 text-[11px] text-ink-500">
                        <CheckCircle2 size={12} className="mt-0.5 shrink-0 text-ink-400" /> {note}
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            ))}
            {visible.length === 0 && <EmptyState icon={XCircle} title="No drafts of this type" />}
          </div>
        </div>
      )}
    </div>
  );
}
