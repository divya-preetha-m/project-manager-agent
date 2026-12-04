import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, Link2, RefreshCw, Server, ShieldCheck } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, CardHeader, EmptyState, ErrorBanner, Loading, Notice, PageHeader, StatCard } from "../components/ui";
import { STATUS_TONE, fmtDateTime, titleize } from "../lib/format";

export default function JiraIntegration() {
  const { isAdmin, isManager } = useAuth();
  const projects = useApi("/projects");
  const integrations = useApi("/integrations");
  const [projectId, setProjectId] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!projectId && projects.data?.length) setProjectId(String(projects.data[0].id));
  }, [projects.data, projectId]);

  const issues = useApi(projectId ? `/integrations/jira/issues?project_id=${projectId}` : null);
  const integration = (integrations.data || []).find((item) => item.provider === "jira");

  async function sync() {
    if (!projectId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const { data } = await api.post(`/integrations/jira/sync?project_id=${projectId}`);
      setMessage(`${data.message} ${data.created} new, ${data.updated} updated.`);
      issues.refresh();
      integrations.refresh();
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function test() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const { data } = await api.post("/integrations/jira/test");
      setMessage(data.message);
      integrations.refresh();
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  if (projects.loading || integrations.loading) return <Loading label="Loading Jira connector…" />;

  const list = issues.data || [];
  const linked = list.filter((issue) => issue.linked_action_items > 0).length;
  const withActivity = list.filter((issue) => issue.activity_count > 0).length;
  const mismatches = list.filter(
    (issue) =>
      (issue.activity_count > 0 && ["To Do", "Backlog", "Open"].includes(issue.status)) ||
      (["Done", "Closed"].includes(issue.status) && issue.activity_count === 0)
  ).length;

  return (
    <div>
      <PageHeader
        eyebrow="Integrations"
        title="Jira"
        description="Read projects and issues, and write only what a project manager has approved. Suggestions arrive as drafts, never as direct changes."
        actions={
          <>
            <select className="input w-48" value={projectId} onChange={(event) => setProjectId(event.target.value)}>
              {(projects.data || []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.name}
                </option>
              ))}
            </select>
            {isManager && (
              <button type="button" className="btn-secondary" onClick={sync} disabled={busy || !projectId}>
                <RefreshCw size={15} className={busy ? "animate-spin" : ""} /> Sync issues
              </button>
            )}
            {isAdmin && (
              <button type="button" className="btn-secondary" onClick={test} disabled={busy}>
                <Server size={15} /> Test connection
              </button>
            )}
          </>
        }
      />

      <ErrorBanner message={error || issues.error || integrations.error} />
      {message && (
        <div className="mb-4 flex items-start gap-2 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">
          <CheckCircle2 size={16} className="mt-0.5" /> {message}
        </div>
      )}

      {integration && (
        <Card className="mb-5">
          <CardHeader
            title="Connector status"
            description="Live mode performs real Atlassian REST calls; mock mode is local development data."
            action={
              <div className="flex flex-wrap gap-2">
                <Badge tone={STATUS_TONE[integration.mode] || "slate"}>{integration.mode.toUpperCase()}</Badge>
                <Badge tone={STATUS_TONE[integration.status] || "slate"}>{titleize(integration.status)}</Badge>
              </div>
            }
          />
          <div className="grid gap-4 px-5 py-4 sm:grid-cols-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">Mode</p>
              <p className="mt-1 text-sm text-ink-700">
                {integration.configured
                  ? "Credentials detected — live calls available."
                  : "No credentials — mock adapter, no Jira call is made."}
              </p>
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
              <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-400">Last checked</p>
              <p className="mt-1 text-sm text-ink-700">
                {integration.last_checked_at ? fmtDateTime(integration.last_checked_at) : "Never"}
              </p>
              {integration.last_error && <p className="mt-1 text-xs text-rose-600">{integration.last_error}</p>}
            </div>
          </div>
          {integration.mode === "mock" && (
            <div className="border-t border-ink-100 px-5 py-3">
              <Notice tone="amber" icon={AlertTriangle}>
                Mock mode: the issue table below is local development data. Approved action items are written to a local mock
                issue key, not to Jira. Add credentials in <code>backend/.env</code> and switch the connector to live in
                Settings.
              </Notice>
            </div>
          )}
        </Card>
      )}

      <div className="mb-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Issues synced" value={list.length} icon={Link2} />
        <StatCard label="With GitHub activity" value={withActivity} icon={Link2} tone="blue" hint="Matched with confidence" />
        <StatCard label="Linked to approved work" value={linked} icon={ShieldCheck} tone="green" />
        <StatCard label="Signals to verify" value={mismatches} icon={AlertTriangle} tone={mismatches ? "amber" : "slate"} />
      </div>

      <Card className="overflow-hidden">
        <CardHeader
          title="Issues"
          description="Status suggestions are generated by the Jira & GitHub agent and require approval."
          action={
            <Link to="/review-queue" className="text-xs font-semibold text-brand-600">
              Review suggestions
            </Link>
          }
        />
        {issues.loading ? (
          <Loading />
        ) : list.length === 0 ? (
          <EmptyState
            icon={Link2}
            title="No Jira issues"
            description={
              isManager
                ? "Run a sync to fetch issues for this project, or approve a meeting analysis first."
                : "Ask a project manager to sync this project's Jira issues."
            }
          />
        ) : (
          <div className="overflow-x-auto scroll-thin">
            <table className="min-w-full divide-y divide-ink-100">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">Key</th>
                  <th className="px-4 py-3">Summary</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Assignee</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Activity</th>
                  <th className="px-4 py-3">Signal</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100 bg-white">
                {list.map((issue) => {
                  const statusLower = issue.status.toLowerCase();
                  const notReflected = issue.activity_count > 0 && ["to do", "backlog", "open"].includes(statusLower);
                  const noActivity = ["done", "closed"].includes(statusLower) && issue.activity_count === 0;
                  return (
                    <tr key={issue.id} className="hover:bg-ink-50/60">
                      <td className="table-cell font-mono text-xs">{issue.issue_key}</td>
                      <td className="table-cell max-w-xs">
                        <span className="block truncate font-medium text-ink-800">{issue.summary}</span>
                        <span className="text-[11px] text-ink-400">{issue.linked_action_items} linked action item(s)</span>
                      </td>
                      <td className="table-cell">
                        <Badge tone={statusLower === "done" ? "green" : statusLower === "in progress" ? "blue" : "slate"}>
                          {issue.status}
                        </Badge>
                      </td>
                      <td className="table-cell">{issue.assignee || "Unassigned"}</td>
                      <td className="table-cell">{issue.issue_type}</td>
                      <td className="table-cell">{issue.activity_count}</td>
                      <td className="table-cell">
                        {notReflected ? (
                          <Badge tone="amber">Code says started</Badge>
                        ) : noActivity ? (
                          <Badge tone="red">No code evidence</Badge>
                        ) : (
                          <Badge tone="slate">No signal</Badge>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
