import { useMemo, useState } from "react";
import { AlertTriangle, Quote, ShieldAlert } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, EmptyState, ErrorBanner, Loading, Modal, PageHeader, StatCard } from "../components/ui";
import Evidence from "../components/Evidence";
import { STATUS_TONE, fmtDate, titleize } from "../lib/format";

const KINDS = ["risk", "assumption", "issue", "dependency"];
const STATUSES = ["open", "mitigated", "accepted", "closed"];

export default function Risks() {
  const { isManager } = useAuth();
  const { data, loading, error, refresh } = useApi("/risks");
  const projects = useApi("/projects");
  const [kind, setKind] = useState("all");
  const [projectFilter, setProjectFilter] = useState("all");
  const [selected, setSelected] = useState(null);
  const [busyId, setBusyId] = useState(null);
  const [actionError, setActionError] = useState("");

  const rows = useMemo(() => {
    let list = data || [];
    if (kind !== "all") list = list.filter((risk) => risk.kind === kind);
    if (projectFilter !== "all") list = list.filter((risk) => String(risk.project_id) === projectFilter);
    const severityOrder = { critical: 0, high: 1, medium: 2, low: 3 };
    return [...list].sort((a, b) => (severityOrder[a.severity] ?? 9) - (severityOrder[b.severity] ?? 9));
  }, [data, kind, projectFilter]);

  const stats = useMemo(() => {
    const list = data || [];
    return {
      open: list.filter((risk) => risk.status === "open").length,
      severe: list.filter((risk) => ["high", "critical"].includes(risk.severity) && risk.status !== "closed").length,
      dependencies: list.filter((risk) => risk.kind === "dependency").length,
      mitigated: list.filter((risk) => risk.status === "mitigated").length,
    };
  }, [data]);

  async function update(risk, patch) {
    setBusyId(risk.id);
    setActionError("");
    try {
      await api.patch(`/risks/${risk.id}`, patch);
      refresh();
    } catch (err) {
      setActionError(apiError(err));
    } finally {
      setBusyId(null);
    }
  }

  if (loading) return <Loading label="Loading risk log…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Delivery"
        title="Risks & issues"
        description="Risks, assumptions, issues and dependencies extracted from transcripts with evidence. Updates merge into existing entries instead of creating duplicates."
        actions={
          <select className="input w-44" value={projectFilter} onChange={(event) => setProjectFilter(event.target.value)}>
            <option value="all">All projects</option>
            {(projects.data || []).map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        }
      />

      <ErrorBanner message={error || actionError} onRetry={refresh} />

      <div className="mb-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Open" value={stats.open} icon={ShieldAlert} tone="amber" hint="Needs an owner review" />
        <StatCard label="High / critical" value={stats.severe} icon={AlertTriangle} tone="red" hint="Escalate this week" />
        <StatCard label="Dependencies" value={stats.dependencies} icon={Quote} tone="blue" hint="External blockers" />
        <StatCard label="Mitigated" value={stats.mitigated} icon={ShieldAlert} tone="green" hint="Controls in place" />
      </div>

      <div className="mb-4 flex flex-wrap gap-1.5">
        {["all", ...KINDS].map((item) => (
          <button
            key={item}
            type="button"
            onClick={() => setKind(item)}
            className={`rounded-full px-3 py-1 text-xs font-medium capitalize ${
              kind === item ? "bg-ink-900 text-white" : "bg-white text-ink-600 ring-1 ring-ink-200 hover:bg-ink-50"
            }`}
          >
            {item === "all" ? "All entries" : item}
            {item !== "all" && ` (${(data || []).filter((risk) => risk.kind === item).length})`}
          </button>
        ))}
      </div>

      {rows.length === 0 ? (
        <EmptyState
          icon={ShieldAlert}
          title="No risks logged"
          description="Approve a risk draft from a meeting analysis, or record one directly once the meeting is reviewed."
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((risk) => (
            <Card key={risk.id} className="flex flex-col p-5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex flex-wrap gap-1.5">
                  <Badge tone="purple">{titleize(risk.kind)}</Badge>
                  <Badge tone={STATUS_TONE[risk.severity] || "slate"}>{titleize(risk.severity)}</Badge>
                  <Badge tone={STATUS_TONE[risk.status] || "slate"}>{titleize(risk.status)}</Badge>
                </div>
                <button
                  type="button"
                  className="rounded-md p-1 text-ink-400 hover:bg-ink-100"
                  onClick={() => setSelected(risk)}
                  title="Evidence"
                >
                  <Quote size={14} />
                </button>
              </div>

              <h3 className="mt-2.5 text-sm font-semibold leading-snug text-ink-900">{risk.title}</h3>
              <p className="mt-1 line-clamp-3 text-xs leading-relaxed text-ink-500">{risk.description}</p>

              <div className="mt-3 border-l-2 border-ink-200 pl-3">
                <p className="line-clamp-3 text-xs italic text-ink-500">“{risk.evidence_quote}”</p>
              </div>

              <div className="mt-auto flex items-end justify-between gap-2 pt-4">
                <div className="text-[11px] text-ink-400">
                  <p>Project #{risk.project_id}</p>
                  <p>Logged {fmtDate(risk.created_at)}</p>
                </div>
                {isManager ? (
                  <select
                    className="input w-28 py-1 text-xs"
                    value={risk.status}
                    disabled={busyId === risk.id}
                    onChange={(event) => update(risk, { status: event.target.value })}
                  >
                    {STATUSES.map((status) => (
                      <option key={status} value={status}>
                        {titleize(status)}
                      </option>
                    ))}
                  </select>
                ) : (
                  <span className="text-[11px] text-ink-400">{titleize(risk.likelihood)} likelihood</span>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={Boolean(selected)} onClose={() => setSelected(null)} title={selected?.title} description="Risk entry evidence">
        {selected && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Badge tone="purple">{titleize(selected.kind)}</Badge>
              <Badge tone={STATUS_TONE[selected.severity] || "slate"}>{titleize(selected.severity)}</Badge>
              <Badge tone={STATUS_TONE[selected.status] || "slate"}>{titleize(selected.status)}</Badge>
            </div>
            <p className="text-sm text-ink-600">{selected.description}</p>
            <Evidence quote={selected.evidence_quote} lineIds={selected.evidence_line_ids} meetingId={selected.meeting_id} />
          </div>
        )}
      </Modal>
    </div>
  );
}
