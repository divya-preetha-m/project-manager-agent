import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { CalendarDays, FolderKanban, Plus, Search } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import {
  Badge,
  Card,
  EmptyState,
  ErrorBanner,
  Field,
  Loading,
  PageHeader,
  ProgressBar,
  Modal,
} from "../components/ui";
import { STATUS_TONE, fmtDate, titleize } from "../lib/format";

const EMPTY_FORM = {
  key: "",
  name: "",
  description: "",
  scope_statement: "",
  target_date: "",
  jira_project_key: "",
  github_repo: "",
};

export default function Projects() {
  const { isManager } = useAuth();
  const { data, loading, error, refresh } = useApi("/projects");
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");

  const projects = useMemo(() => {
    const rows = data || [];
    const term = search.trim().toLowerCase();
    if (!term) return rows;
    return rows.filter(
      (project) =>
        project.name.toLowerCase().includes(term) ||
        project.key.toLowerCase().includes(term) ||
        (project.description || "").toLowerCase().includes(term)
    );
  }, [data, search]);

  async function createProject(event) {
    event.preventDefault();
    setSaving(true);
    setFormError("");
    try {
      await api.post("/projects", {
        ...form,
        target_date: form.target_date || null,
        jira_project_key: form.jira_project_key || null,
        github_repo: form.github_repo || null,
      });
      setCreating(false);
      setForm(EMPTY_FORM);
      refresh();
    } catch (err) {
      setFormError(apiError(err));
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <Loading label="Loading projects…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Delivery"
        title="Projects"
        description="Every project, its health and the work that still needs an owner."
        actions={
          <>
            <div className="relative">
              <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-400" />
              <input
                className="input w-56 pl-9"
                placeholder="Search projects"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
            {isManager && (
              <button type="button" className="btn-primary" onClick={() => setCreating(true)}>
                <Plus size={15} /> New project
              </button>
            )}
          </>
        }
      />

      <ErrorBanner message={error} onRetry={refresh} />

      {projects.length === 0 ? (
        <EmptyState
          icon={FolderKanban}
          title="No projects found"
          description={isManager ? "Create a project to start analysing meetings against its scope." : "You are not a member of any project yet."}
          action={
            isManager ? (
              <button type="button" className="btn-primary" onClick={() => setCreating(true)}>
                <Plus size={15} /> New project
              </button>
            ) : null
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {projects.map((project) => (
            <Link
              key={project.id}
              to={`/projects/${project.id}`}
              className="card group flex flex-col p-5 transition hover:border-brand-300 hover:shadow-md"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="rounded-md bg-ink-900 px-1.5 py-0.5 text-[10px] font-semibold tracking-wide text-white">
                      {project.key}
                    </span>
                    <Badge tone={STATUS_TONE[project.health] || "slate"} dot>
                      {titleize(project.health)}
                    </Badge>
                  </div>
                  <h3 className="mt-2 truncate text-base font-semibold text-ink-900 group-hover:text-brand-700">
                    {project.name}
                  </h3>
                  <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-ink-500">{project.description}</p>
                </div>
              </div>

              <div className="mt-4">
                <div className="mb-1.5 flex items-center justify-between text-[11px] text-ink-500">
                  <span>{project.progress_percent}% complete</span>
                  <span>
                    {project.open_action_items - project.overdue_action_items} open · {project.overdue_action_items} overdue
                  </span>
                </div>
                <ProgressBar
                  value={project.progress_percent}
                  tone={project.overdue_action_items ? "amber" : "green"}
                />
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-ink-100 pt-3 text-[11px] text-ink-500">
                <span className="flex items-center gap-1.5">
                  <CalendarDays size={13} /> {project.target_date ? fmtDate(project.target_date) : "No target date"}
                </span>
                {project.pending_drafts > 0 ? (
                  <Badge tone="amber">{project.pending_drafts} drafts</Badge>
                ) : (
                  <span className="text-ink-400">{project.open_action_items} items</span>
                )}
              </div>
            </Link>
          ))}
        </div>
      )}

      <Modal
        open={creating}
        onClose={() => setCreating(false)}
        title="New project"
        description="The scope statement is used by the scope-change agent to detect additions."
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setCreating(false)}>
              Cancel
            </button>
            <button type="submit" form="project-form" className="btn-primary" disabled={saving}>
              {saving ? "Creating…" : "Create project"}
            </button>
          </>
        }
      >
        <form id="project-form" onSubmit={createProject} className="grid gap-4 sm:grid-cols-2">
          <Field label="Project key">
            <input
              className="input"
              required
              maxLength={20}
              placeholder="ATLAS"
              value={form.key}
              onChange={(event) => setForm({ ...form, key: event.target.value.toUpperCase() })}
            />
          </Field>
          <Field label="Project name">
            <input
              className="input"
              required
              placeholder="Atlas Platform"
              value={form.name}
              onChange={(event) => setForm({ ...form, name: event.target.value })}
            />
          </Field>
          <Field label="Description" className="sm:col-span-2">
            <textarea
              className="input min-h-[70px]"
              placeholder="What this project delivers"
              value={form.description}
              onChange={(event) => setForm({ ...form, description: event.target.value })}
            />
          </Field>
          <Field label="Agreed scope" className="sm:col-span-2" hint="Used to detect out-of-scope requests in meetings.">
            <textarea
              className="input min-h-[80px]"
              placeholder="Committed deliverables, explicitly out-of-scope items"
              value={form.scope_statement}
              onChange={(event) => setForm({ ...form, scope_statement: event.target.value })}
            />
          </Field>
          <Field label="Target date">
            <input
              type="date"
              className="input"
              value={form.target_date}
              onChange={(event) => setForm({ ...form, target_date: event.target.value })}
            />
          </Field>
          <Field label="Jira project key">
            <input
              className="input"
              placeholder="ATLAS"
              value={form.jira_project_key}
              onChange={(event) => setForm({ ...form, jira_project_key: event.target.value.toUpperCase() })}
            />
          </Field>
          <Field label="GitHub repository" className="sm:col-span-2">
            <input
              className="input"
              placeholder="owner/repository"
              value={form.github_repo}
              onChange={(event) => setForm({ ...form, github_repo: event.target.value })}
            />
          </Field>
          {formError && (
            <div className="sm:col-span-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
              {formError}
            </div>
          )}
        </form>
      </Modal>
    </div>
  );
}
