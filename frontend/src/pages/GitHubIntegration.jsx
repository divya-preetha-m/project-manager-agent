import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, GitBranch, Github, GitPullRequest, MessageSquare, RefreshCw } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, CardHeader, EmptyState, ErrorBanner, Loading, Notice, PageHeader } from "../components/ui";
import { STATUS_TONE, fmtDateTime, fromNow, titleize } from "../lib/format";

const ICONS = { commit: GitBranch, pull_request: GitPullRequest, issue: MessageSquare };

export default function GitHubIntegration() {
  const { isManager } = useAuth();
  const projects = useApi("/projects");
  const integrations = useApi("/integrations");
  const [projectId, setProjectId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!projectId && projects.data?.length) setProjectId(String(projects.data[0].id));
  }, [projects.data, projectId]);

  const activity = useApi(projectId ? `/integrations/github/activity?project_id=${projectId}` : null);
  const integration = (integrations.data || []).find((item) => item.provider === "github");
  const project = (projects.data || []).find((item) => String(item.id) === projectId);

  async function sync() {
    if (!projectId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const { data } = await api.post(`/integrations/github/sync?project_id=${projectId}`);
      setMessage(`${data.message} ${data.created} new, ${data.updated} updated.`);
      activity.refresh();
      integrations.refresh();
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  if (projects.loading || integrations.loading) return <Loading label="Loading GitHub connector…" />;

  const rows = activity.data || [];
  const matched = rows.filter((item) => item.match_status === "matched").length;
  const uncertain = rows.filter((item) => item.match_status === "uncertain").length;

  return (
    <div>
      <PageHeader
        eyebrow="Integrations"
        title="GitHub"
        description="Commits, pull requests and issues, matched to Jira tasks with a confidence score. Low-confidence matches are sent to a human."
        actions={
          <>
            <select className="input w-48" value={projectId} onChange={(event) => setProjectId(event.target.value)}>
              {(projects.data || []).map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
            {isManager && (
              <button type="button" className="btn-secondary" onClick={sync} disabled={busy || !projectId}>
                <RefreshCw size={15} className={busy ? "animate-spin" : ""} /> Sync activity
              </button>
            )}
          </>
        }
      />

      <ErrorBanner message={error || activity.error || integrations.error} />
      {message && (
        <div className="mb-4 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">{message}</div>
      )}

      {integration && (
        <Card className="mb-5">
          <CardHeader
            title="Connector status"
            description="Live mode calls the GitHub REST API with a personal access token."
            action={
              <div className="flex gap-2">
                <Badge tone={STATUS_TONE[integration.mode] || "slate"}>{integration.mode.toUpperCase()}</Badge>
                <Badge tone={STATUS_TONE[integration.status] || "slate"}>{titleize(integration.status)}</Badge>
              </div>
            }
          />
          <div className="grid gap-4 px-5 py-4 sm:grid-cols-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">Repository</p>
              <p className="mt-1 text-sm text-ink-700">{project?.github_repo || "Not configured on this project"}</p>
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">Required environment</p>
              <div className="mt-1 flex flex-wrap gap-1">
                {integration.required_env.map((name) => (
                  <code key={name} className="rounded bg-ink-100 px-1.5 py-0.5 text-[11px] text-ink-600">
                    {name}
                  </code>
                ))}
              </div>
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">Match quality</p>
              <p className="mt-1 text-sm text-ink-700">
                {matched} matched · {uncertain} uncertain
              </p>
            </div>
          </div>
          {integration.mode === "mock" && (
            <div className="border-t border-ink-100 px-5 py-3">
              <Notice tone="amber" icon={AlertTriangle}>
                Mock mode: this activity is local development data, not GitHub. Matches are computed with the same production
                matching algorithm so the review flow can be tested end to end.
              </Notice>
            </div>
          )}
        </Card>
      )}

      <Card className="overflow-hidden">
        <CardHeader
          title={`Activity (${rows.length})`}
          description="Explicit issue keys score highest; keyword overlap is scored and reviewed when uncertain."
          action={
            <Link to="/review-queue" className="text-xs font-semibold text-brand-600">
              Review mismatches
            </Link>
          }
        />
        {activity.loading ? (
          <Loading />
        ) : rows.length === 0 ? (
          <EmptyState icon={Github} title="No activity synced" description="Run a sync to fetch commits, pull requests and issues." />
        ) : (
          <div className="divide-y divide-ink-100">
            {rows.map((item) => {
              const Icon = ICONS[item.kind] || Github;
              return (
                <div key={item.id} className="flex flex-col gap-2 px-5 py-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="flex min-w-0 items-start gap-3">
                    <span className="mt-0.5 rounded-lg bg-ink-100 p-1.5 text-ink-600">
                      <Icon size={14} />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-ink-800">{item.title}</p>
                      <p className="mt-0.5 text-xs text-ink-500">
                        {item.kind.replace("_", " ")} · {item.author || "unknown"} ·{" "}
                        {item.branch ? <code className="text-[11px]">{item.branch}</code> : "no branch"} ·{" "}
                        {fromNow(item.occurred_at)}
                      </p>
                      {item.url && (
                        <a href={item.url} target="_blank" rel="noreferrer" className="text-[11px] font-medium text-brand-600">
                          Open on GitHub
                        </a>
                      )}
                    </div>
                  </div>
                  <div className="flex shrink-0 flex-wrap items-center gap-2 sm:justify-end">
                    {item.matched_jira_key ? (
                      <Badge tone="indigo">{item.matched_jira_key}</Badge>
                    ) : (
                      <Badge tone="slate">Unmatched</Badge>
                    )}
                    <Badge tone={STATUS_TONE[item.match_status] || "slate"}>
                      {item.match_status} · {item.match_confidence ? `${Math.round(item.match_confidence * 100)}%` : "—"}
                    </Badge>
                    {item.match_status === "uncertain" && (
                      <span className="flex items-center gap-1 text-[11px] font-medium text-amber-600">
                        <AlertTriangle size={12} /> Human review
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      <p className="mt-4 text-xs text-ink-400">
        Last synced {integration?.last_checked_at ? fmtDateTime(integration.last_checked_at) : "never"}. Only approved status
        changes are ever written back to Jira; GitHub itself is read-only in this application.
      </p>
    </div>
  );
}
