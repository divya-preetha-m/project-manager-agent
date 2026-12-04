import { useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Github,
  Link2,
  Lock,
  Plug,
  Server,
  Settings,
  ShieldCheck,
  Sparkles,
  Users,
} from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, CardHeader, ErrorBanner, Loading, Notice, PageHeader } from "../components/ui";
import { STATUS_TONE, titleize } from "../lib/format";

const PROVIDER_ICON = { jira: Link2, github: Github, teams: Users };
const PROVIDER_LINK = { jira: "/integrations/jira", github: "/integrations/github" };

export default function SettingsPage() {
  const { isAdmin } = useAuth();
  const settings = useApi("/settings");
  const integrations = useApi("/integrations");
  const [busy, setBusy] = useState(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function test(provider) {
    setBusy(provider);
    setError("");
    setMessage("");
    try {
      const { data } = await api.post(`/integrations/${provider}/test`);
      setMessage(`${titleize(provider)}: ${data.message}`);
      integrations.refresh();
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(null);
    }
  }

  if (settings.loading || integrations.loading) return <Loading label="Loading settings…" />;
  if (settings.error) return <ErrorBanner message={settings.error} onRetry={settings.refresh} />;
  const data = settings.data;

  return (
    <div>
      <PageHeader
        eyebrow="Workspace"
        title="Settings & integrations"
        description="AI provider, connectors, privacy guarantees and the permission model. Secrets are read from the environment and never displayed here."
      />

      <ErrorBanner message={error || integrations.error} />
      {message && (
        <div className="mb-4 flex items-start gap-2 rounded-lg border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-800">
          <CheckCircle2 size={16} className="mt-0.5" /> {message}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="AI engine"
            description="Provider abstraction with strict structured-output validation"
            action={<Bot size={16} className="text-ink-400" />}
          />
          <div className="space-y-3 px-5 py-4 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-ink-500">Provider</span>
              <Badge tone="indigo">{data.ai.provider}</Badge>
            </div>
            <div className="flex items-center justify-between gap-4">
              <span className="text-ink-500">Model / engine</span>
              <span className="truncate text-right text-xs text-ink-700">{data.ai.model}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-ink-500">External LLM configured</span>
              <Badge tone={data.ai.configured ? "green" : "amber"}>{data.ai.configured ? "Yes" : "No"}</Badge>
            </div>
            <div className="flex items-center justify-between gap-4">
              <span className="text-ink-500">Mode</span>
              <span className="text-right text-xs text-ink-700">{data.ai.mode}</span>
            </div>
            <p className="rounded-lg bg-ink-50 px-3 py-2 text-xs leading-relaxed text-ink-600">
              With no LLM key the deterministic engine extracts summaries, decisions, actions, risks and scope changes — all
              evidence-validated. Set <code>AI_PROVIDER=openai</code> and <code>OPENAI_API_KEY</code> in{" "}
              <code>backend/.env</code> to add generative summaries. Malformed or invented JSON is rejected either way.
            </p>
            {!data.ai.configured && (
              <Notice tone="amber" icon={AlertTriangle}>
                Running the deterministic extraction engine. No transcript content leaves this server.
              </Notice>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Privacy & security"
            description="Private meetings are protected before any model or connector is reached"
            action={<Lock size={16} className="text-ink-400" />}
          />
          <ul className="space-y-2 px-5 py-4 text-sm text-ink-600">
            <li className="flex items-start gap-2">
              <ShieldCheck size={15} className="mt-0.5 shrink-0 text-emerald-500" />
              Private meetings: never fetched by non-managers, never analysed, never sent to an LLM provider.
            </li>
            <li className="flex items-start gap-2">
              <ShieldCheck size={15} className="mt-0.5 shrink-0 text-emerald-500" />
              No customer data is used for model training.
            </li>
            <li className="flex items-start gap-2">
              <ShieldCheck size={15} className="mt-0.5 shrink-0 text-emerald-500" />
              Every draft must have a transcript quote that exists in the source; otherwise it is discarded.
            </li>
            <li className="flex items-start gap-2">
              <ShieldCheck size={15} className="mt-0.5 shrink-0 text-emerald-500" />
              Credentials live in environment variables only and are never returned by the API.
            </li>
            <li className="flex items-start gap-2">
              <ShieldCheck size={15} className="mt-0.5 shrink-0 text-emerald-500" />
              Role checks are enforced server-side on every endpoint.
            </li>
          </ul>
          <div className="border-t border-ink-100 px-5 py-3 text-xs text-ink-500">
            Environment: <span className="font-mono">{data.environment}</span>
          </div>
        </Card>
      </div>

      <Card className="mt-4 overflow-hidden">
        <CardHeader
          title="Integrations"
          description="Every connector reports whether it is live or a clearly-labelled mock adapter"
          action={<Plug size={16} className="text-ink-400" />}
        />
        <div className="divide-y divide-ink-100">
          {(integrations.data || []).map((integration) => {
            const Icon = PROVIDER_ICON[integration.provider] || Settings;
            return (
              <div key={integration.provider} className="flex flex-col gap-3 px-5 py-4 lg:flex-row lg:items-center lg:justify-between">
                <div className="flex items-start gap-3">
                  <span className="rounded-lg bg-ink-100 p-2 text-ink-600">
                    <Icon size={16} />
                  </span>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold text-ink-800">{titleize(integration.provider)}</p>
                      <Badge tone={STATUS_TONE[integration.mode] || "slate"}>{integration.mode}</Badge>
                      <Badge tone={STATUS_TONE[integration.status] || "slate"}>{titleize(integration.status)}</Badge>
                      {integration.configured ? (
                        <Badge tone="green">Credentials present</Badge>
                      ) : (
                        <Badge tone="amber">Setup required</Badge>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-ink-500">
                      Required:{" "}
                      {integration.required_env.map((name) => (
                        <code key={name} className="mr-1 rounded bg-ink-100 px-1 py-0.5 text-[10px]">
                          {name}
                        </code>
                      ))}
                    </p>
                    {integration.last_error && <p className="mt-1 text-xs text-rose-600">{integration.last_error}</p>}
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {isAdmin && (
                    <button
                      type="button"
                      className="btn-secondary text-xs"
                      onClick={() => test(integration.provider)}
                      disabled={busy === integration.provider}
                    >
                      <Server size={13} /> {busy === integration.provider ? "Testing…" : "Test connection"}
                    </button>
                  )}
                  {PROVIDER_LINK[integration.provider] && (
                    <Link to={PROVIDER_LINK[integration.provider]} className="btn-secondary text-xs">
                      Open
                    </Link>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        <div className="border-t border-ink-100 px-5 py-3">
          <Notice tone="amber" icon={AlertTriangle}>
            Mock adapters are used for local development only and are labelled in the UI. Add real credentials to{" "}
            <code>backend/.env</code> and restart the API to switch a connector to live. Transcript upload always works,
            even without Teams transcription access.
          </Notice>
        </div>
      </Card>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="MCP servers"
            description="Model Context Protocol connectors over streamable HTTP"
            action={<Sparkles size={16} className="text-ink-400" />}
          />
          <div className="px-5 py-4">
            {!isAdmin ? (
              <p className="text-sm text-ink-500">Only admins can inspect MCP server health.</p>
            ) : (data.mcp_servers || []).length === 0 ? (
              <p className="text-sm text-ink-500">
                No MCP servers configured. Add them to <code>MCP_SERVERS</code> in <code>backend/.env</code> as a JSON array of{" "}
                <code>{`{"name","url","token"}`}</code>. The direct REST adapters remain the fallback.
              </p>
            ) : (
              <div className="space-y-3">
                {data.mcp_servers.map((server) => (
                  <div key={server.name} className="rounded-lg border border-ink-200 p-3">
                    <div className="flex items-center justify-between">
                      <p className="text-sm font-medium text-ink-800">{server.name}</p>
                      <Badge tone={server.status === "connected" ? "green" : "red"}>{server.status}</Badge>
                    </div>
                    <p className="mt-1 break-all text-xs text-ink-500">{server.url}</p>
                    {server.tools?.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {server.tools.map((tool) => (
                          <code key={tool} className="rounded bg-ink-100 px-1.5 py-0.5 text-[10px] text-ink-600">
                            {tool}
                          </code>
                        ))}
                      </div>
                    )}
                    {server.error && <p className="mt-1 text-xs text-rose-600">{server.error}</p>}
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader title="Roles & permissions" description="What each role can do" action={<ShieldCheck size={16} className="text-ink-400" />} />
          <dl className="space-y-3 px-5 py-4">
            {Object.entries(data.roles).map(([role, description]) => (
              <div key={role}>
                <dt className="text-xs font-semibold text-ink-800">{titleize(role)}</dt>
                <dd className="text-xs text-ink-500">{description}</dd>
              </div>
            ))}
          </dl>
        </Card>
      </div>

      <p className="mt-6 text-center text-[11px] text-ink-400">
        Atlas PM · AI Project Manager Agent · Approval-gated by design
      </p>
    </div>
  );
}
