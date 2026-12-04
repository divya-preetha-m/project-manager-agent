import { useMemo, useState } from "react";
import { History, Sparkles, User } from "lucide-react";
import { useApi } from "../hooks/useApi";
import { Badge, Card, EmptyState, ErrorBanner, Loading, Modal, PageHeader } from "../components/ui";
import { fmtDateTime, fromNow, titleize } from "../lib/format";

const SOURCE_TONE = { human: "indigo", ai: "purple", system: "slate" };

export default function HistoryPage() {
  const history = useApi("/history?limit=200");
  const projects = useApi("/projects");
  const [projectFilter, setProjectFilter] = useState("all");
  const [entityFilter, setEntityFilter] = useState("all");
  const [selected, setSelected] = useState(null);

  const projectName = (id) => (projects.data || []).find((project) => project.id === id)?.name;

  const rows = useMemo(() => {
    let list = history.data || [];
    if (projectFilter !== "all") list = list.filter((entry) => String(entry.project_id) === projectFilter);
    if (entityFilter !== "all") list = list.filter((entry) => entry.entity_type === entityFilter);
    return list;
  }, [history.data, projectFilter, entityFilter]);

  const entityTypes = useMemo(
    () => Array.from(new Set((history.data || []).map((entry) => entry.entity_type))).sort(),
    [history.data]
  );

  if (history.loading) return <Loading label="Loading audit history…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Audit"
        title="Change history"
        description="Every applied change, edit, rejection and integration operation with the actor and timestamp."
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
            <select className="input w-44" value={entityFilter} onChange={(event) => setEntityFilter(event.target.value)}>
              <option value="all">All entity types</option>
              {entityTypes.map((type) => (
                <option key={type} value={type}>
                  {titleize(type.replace("_", " "))}
                </option>
              ))}
            </select>
          </>
        }
      />

      <ErrorBanner message={history.error} onRetry={history.refresh} />

      {rows.length === 0 ? (
        <EmptyState icon={History} title="No history yet" description="Approve, edit or reject a draft and it will appear here." />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto scroll-thin">
            <table className="min-w-full divide-y divide-ink-100">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">When</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Entity</th>
                  <th className="px-4 py-3">Summary</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100 bg-white">
                {rows.map((entry) => (
                  <tr
                    key={entry.id}
                    className="cursor-pointer hover:bg-ink-50/60"
                    onClick={() => setSelected(entry)}
                  >
                    <td className="table-cell">
                      <span className="block text-xs text-ink-700">{fmtDateTime(entry.created_at)}</span>
                      <span className="text-[11px] text-ink-400">{fromNow(entry.created_at)}</span>
                    </td>
                    <td className="table-cell">
                      <code className="rounded bg-ink-100 px-1.5 py-0.5 text-[11px] text-ink-700">{entry.action}</code>
                    </td>
                    <td className="table-cell">
                      <span className="text-xs text-ink-700">
                        {titleize(entry.entity_type.replace("_", " "))}
                        {entry.entity_id ? ` #${entry.entity_id}` : ""}
                      </span>
                      {entry.project_id && (
                        <span className="block text-[11px] text-ink-400">{projectName(entry.project_id)}</span>
                      )}
                    </td>
                    <td className="table-cell max-w-md">
                      <p className="truncate text-xs text-ink-700">{entry.summary}</p>
                    </td>
                    <td className="table-cell">
                      <span className="flex items-center gap-1.5 text-xs text-ink-700">
                        {entry.source === "ai" ? <Sparkles size={12} className="text-brand-500" /> : <User size={12} className="text-ink-400" />}
                        {entry.actor_label || "system"}
                      </span>
                    </td>
                    <td className="table-cell">
                      <Badge tone={SOURCE_TONE[entry.source] || "slate"}>{titleize(entry.source)}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected ? `${titleize(selected.action)} · ${titleize(selected.entity_type)}` : ""}
        description={selected ? fmtDateTime(selected.created_at) : ""}
      >
        {selected && (
          <div className="space-y-4">
            <p className="text-sm text-ink-700">{selected.summary}</p>
            <div className="flex flex-wrap gap-2">
              <Badge tone={SOURCE_TONE[selected.source] || "slate"}>{titleize(selected.source)}</Badge>
              <Badge tone="slate">{selected.actor_label}</Badge>
              {selected.project_id && <Badge tone="indigo">{projectName(selected.project_id)}</Badge>}
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ink-400">Before</p>
                <pre className="max-h-72 overflow-auto rounded-lg bg-ink-900 p-3 text-[11px] leading-relaxed text-ink-100">
                  {selected.before ? JSON.stringify(selected.before, null, 2) : "—"}
                </pre>
              </div>
              <div>
                <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-ink-400">After</p>
                <pre className="max-h-72 overflow-auto rounded-lg bg-ink-900 p-3 text-[11px] leading-relaxed text-ink-100">
                  {selected.after ? JSON.stringify(selected.after, null, 2) : "—"}
                </pre>
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
