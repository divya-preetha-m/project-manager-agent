import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, CalendarDays, FileText, Lock, Search, Sparkles, Users } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, CardHeader, EmptyState, ErrorBanner, Loading, Notice, PageHeader } from "../components/ui";
import { STATUS_TONE, fmtDateTime, titleize } from "../lib/format";

export default function MeetingTranscript() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { isManager } = useAuth();
  const meeting = useApi(`/meetings/${id}`);
  const transcript = useApi(`/meetings/${id}/transcript`);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const lines = useMemo(() => {
    const rows = transcript.data?.lines || [];
    const term = search.trim().toLowerCase();
    if (!term) return rows;
    return rows.filter(
      (line) => line.text.toLowerCase().includes(term) || (line.speaker || "").toLowerCase().includes(term)
    );
  }, [transcript.data, search]);

  async function analyze() {
    setBusy(true);
    setError("");
    try {
      await api.post(`/meetings/${id}/analyze`, {});
      navigate(`/meetings/${id}/analysis`);
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  if (meeting.loading) return <Loading label="Loading transcript…" />;
  if (meeting.error) return <ErrorBanner message={meeting.error} onRetry={meeting.refresh} />;
  const data = meeting.data;

  return (
    <div>
      <Link to="/meetings" className="mb-4 inline-flex items-center gap-1.5 text-sm text-ink-500 hover:text-ink-800">
        <ArrowLeft size={15} /> Back to meetings
      </Link>

      <PageHeader
        eyebrow="Transcript"
        title={data.title}
        description={`${fmtDateTime(data.meeting_date)} · ${data.line_count} transcript lines · source: ${data.source}`}
        actions={
          <>
            {isManager && (
              <button
                type="button"
                className="btn-primary"
                onClick={analyze}
                disabled={busy || data.is_private}
                title={data.is_private ? "Private meetings cannot be analysed" : "Run all six agents"}
              >
                <Sparkles size={15} /> {busy ? "Running agents…" : "Run AI analysis"}
              </button>
            )}
            {isManager && !data.is_private && (
              <Link to={`/meetings/${id}/analysis`} className="btn-secondary">
                View analysis
              </Link>
            )}
          </>
        }
      />

      <ErrorBanner message={error || transcript.error} />

      {data.is_private && (
        <Notice tone="amber" icon={Lock} className="mb-4">
          <span className="font-semibold">Private meeting.</span> Transcript content is excluded from AI processing, drafts
          and model provider calls. Only admins and project managers can open it.
        </Notice>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <Card className="overflow-hidden">
          <div className="flex flex-col gap-2 border-b border-ink-100 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
            <h3 className="text-sm font-semibold text-ink-900">Speaker transcript</h3>
            <div className="relative">
              <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
              <input
                className="input w-56 py-1.5 pl-8 text-xs"
                placeholder="Search lines or speakers"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
          </div>
          {transcript.loading ? (
            <Loading />
          ) : lines.length === 0 ? (
            <EmptyState icon={FileText} title="No transcript lines" description="This transcript could not be parsed." />
          ) : (
            <div className="max-h-[620px] divide-y divide-ink-50 overflow-y-auto scroll-thin">
              {lines.map((line) => (
                <div key={line.id} className="flex gap-3 px-4 py-3 hover:bg-ink-50/60">
                  <span className="w-14 shrink-0 pt-0.5 font-mono text-[11px] text-ink-400">
                    {line.timestamp_label || "--:--"}
                  </span>
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-ink-700">{line.speaker || "Speaker"}</p>
                    <p className="mt-0.5 text-sm leading-relaxed text-ink-700">{line.text}</p>
                  </div>
                  <span className="ml-auto shrink-0 self-start text-[10px] text-ink-300">#{line.line_number}</span>
                </div>
              ))}
            </div>
          )}
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader title="Meeting info" />
            <dl className="space-y-3 px-5 py-4 text-sm">
              <div className="flex items-start justify-between gap-3">
                <dt className="text-xs text-ink-500">Status</dt>
                <dd>
                  <Badge tone={STATUS_TONE[data.status] || "slate"}>{titleize(data.status)}</Badge>
                </dd>
              </div>
              <div className="flex items-start justify-between gap-3">
                <dt className="text-xs text-ink-500">Visibility</dt>
                <dd>
                  <Badge tone={data.is_private ? "purple" : "slate"}>{data.is_private ? "Private" : "Project"}</Badge>
                </dd>
              </div>
              <div className="flex items-start justify-between gap-3">
                <dt className="text-xs text-ink-500">Analysis engine</dt>
                <dd className="text-right text-xs text-ink-700">{data.analysis_engine || "Not analysed"}</dd>
              </div>
              <div className="flex items-start justify-between gap-3">
                <dt className="text-xs text-ink-500">Drafts pending</dt>
                <dd className="text-xs font-semibold text-ink-800">{data.pending_drafts}</dd>
              </div>
              <div className="flex items-start justify-between gap-3">
                <dt className="text-xs text-ink-500">Uploaded</dt>
                <dd className="text-right text-xs text-ink-700">{fmtDateTime(data.created_at)}</dd>
              </div>
            </dl>
          </Card>

          <Card>
            <CardHeader title="Participants" />
            <div className="space-y-2 px-5 py-4">
              {(data.attendees || []).length === 0 ? (
                <p className="text-xs text-ink-500">No attendees recorded.</p>
              ) : (
                data.attendees.map((name) => (
                  <div key={name} className="flex items-center gap-2 text-sm text-ink-700">
                    <span className="grid h-6 w-6 place-items-center rounded-full bg-ink-100 text-[10px] font-semibold text-ink-600">
                      {name
                        .split(" ")
                        .map((part) => part[0])
                        .slice(0, 2)
                        .join("")}
                    </span>
                    {name}
                  </div>
                ))
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title="Evidence first" />
            <p className="px-5 py-4 text-xs leading-relaxed text-ink-500">
              Every draft produced from this transcript must quote a line that exists here. Drafts whose quote cannot be found
              are discarded before they reach the review queue.
            </p>
          </Card>
        </div>
      </div>
    </div>
  );
}
