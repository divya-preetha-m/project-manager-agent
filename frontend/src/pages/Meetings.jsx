import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CalendarDays, Eye, Lock, LockOpen, Plus, Search, Sparkles, Upload } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, EmptyState, ErrorBanner, Loading, PageHeader } from "../components/ui";
import { STATUS_TONE, fmtDateTime, titleize } from "../lib/format";

export default function Meetings() {
  const navigate = useNavigate();
  const { isManager } = useAuth();
  const { data, loading, error, refresh } = useApi("/meetings");
  const projects = useApi("/projects");
  const [projectFilter, setProjectFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [busyId, setBusyId] = useState(null);
  const [actionError, setActionError] = useState("");

  const projectName = (id) => (projects.data || []).find((project) => project.id === id)?.name || `Project #${id}`;

  const rows = useMemo(() => {
    let list = data || [];
    if (projectFilter !== "all") list = list.filter((meeting) => String(meeting.project_id) === projectFilter);
    const term = search.trim().toLowerCase();
    if (term) list = list.filter((meeting) => meeting.title.toLowerCase().includes(term));
    return list;
  }, [data, projectFilter, search]);

  async function analyze(meeting) {
    setBusyId(meeting.id);
    setActionError("");
    try {
      await api.post(`/meetings/${meeting.id}/analyze`, {});
      navigate(`/meetings/${meeting.id}/analysis`);
    } catch (err) {
      setActionError(apiError(err));
    } finally {
      setBusyId(null);
    }
  }

  async function togglePrivate(meeting) {
    setBusyId(meeting.id);
    setActionError("");
    try {
      await api.patch(`/meetings/${meeting.id}`, { is_private: !meeting.is_private });
      refresh();
    } catch (err) {
      setActionError(apiError(err));
    } finally {
      setBusyId(null);
    }
  }

  if (loading) return <Loading label="Loading meetings…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Meetings"
        title="Transcripts"
        description="Upload a Teams transcript or paste one manually. Private meetings are never analysed, stored as drafts or sent to a model."
        actions={
          <>
            <div className="relative">
              <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
              <input
                className="input w-52 pl-9"
                placeholder="Search meetings"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
            <select className="input w-44" value={projectFilter} onChange={(event) => setProjectFilter(event.target.value)}>
              <option value="all">All projects</option>
              {(projects.data || []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
            <Link to="/meetings/upload" className="btn-primary">
              <Plus size={15} /> New transcript
            </Link>
          </>
        }
      />

      <ErrorBanner message={error || actionError} onRetry={refresh} />

      {rows.length === 0 ? (
        <EmptyState
          icon={Upload}
          title="No meetings yet"
          description="Upload a .txt, .vtt or .srt transcript (or paste the text) to run the analysis agents."
          action={
            <Link to="/meetings/upload" className="btn-primary">
              <Plus size={15} /> Upload transcript
            </Link>
          }
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto scroll-thin">
            <table className="min-w-full divide-y divide-ink-100">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">Meeting</th>
                  <th className="px-4 py-3">Project</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Source</th>
                  <th className="px-4 py-3">Lines</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100 bg-white">
                {rows.map((meeting) => (
                  <tr key={meeting.id} className="hover:bg-ink-50/60">
                    <td className="px-4 py-3">
                      <Link to={`/meetings/${meeting.id}`} className="text-sm font-medium text-ink-800 hover:text-brand-700">
                        {meeting.title}
                      </Link>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5">
                        {meeting.is_private && <Badge tone="purple">Private · excluded from AI</Badge>}
                        {meeting.pending_drafts > 0 && <Badge tone="amber">{meeting.pending_drafts} pending drafts</Badge>}
                        {meeting.original_filename && (
                          <span className="text-[11px] text-ink-400">{meeting.original_filename}</span>
                        )}
                      </div>
                    </td>
                    <td className="table-cell">{projectName(meeting.project_id)}</td>
                    <td className="table-cell">{fmtDateTime(meeting.meeting_date)}</td>
                    <td className="table-cell">
                      <span className="inline-flex items-center gap-1.5 text-xs text-ink-500">
                        <CalendarDays size={13} /> {meeting.source}
                      </span>
                    </td>
                    <td className="table-cell">{meeting.line_count}</td>
                    <td className="table-cell">
                      <Badge tone={STATUS_TONE[meeting.status] || "slate"}>{titleize(meeting.status)}</Badge>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center justify-end gap-1">
                        <Link
                          to={`/meetings/${meeting.id}`}
                          className="rounded-md p-1.5 text-ink-500 hover:bg-ink-100"
                          title="View transcript"
                        >
                          <Eye size={15} />
                        </Link>
                        {isManager && (
                          <>
                            <Link
                              to={`/meetings/${meeting.id}/analysis`}
                              className="rounded-md p-1.5 text-ink-500 hover:bg-ink-100"
                              title="AI analysis"
                            >
                              <Sparkles size={15} />
                            </Link>
                            <button
                              type="button"
                              onClick={() => analyze(meeting)}
                              disabled={busyId === meeting.id || meeting.is_private}
                              className="btn-secondary px-2 py-1 text-[11px]"
                              title={meeting.is_private ? "Private meetings cannot be analysed" : "Run analysis"}
                            >
                              {busyId === meeting.id ? "Running…" : "Analyse"}
                            </button>
                            <button
                              type="button"
                              onClick={() => togglePrivate(meeting)}
                              disabled={busyId === meeting.id}
                              className="rounded-md p-1.5 text-ink-500 hover:bg-ink-100"
                              title={meeting.is_private ? "Make visible to the project team" : "Mark private"}
                            >
                              {meeting.is_private ? <LockOpen size={15} /> : <Lock size={15} />}
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
