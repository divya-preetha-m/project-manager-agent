import { useMemo, useState } from "react";
import { Mail, Plus, ShieldCheck, UserCog, Users } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, CardHeader, EmptyState, ErrorBanner, Field, Loading, Modal, Notice, PageHeader } from "../components/ui";
import { ROLE_LABELS, fmtDate, initials } from "../lib/format";

const ROLES = ["admin", "project_manager", "team_member", "sponsor"];

const ROLE_DESCRIPTION = {
  project_manager: "Reviews and approves AI drafts, manages risks, scope and private meetings.",
  team_member: "Sees only their own action items and can update their status.",
  sponsor: "Read-only access to project progress and forecasts.",
  admin: "Manages integrations, projects, members and permissions.",
};

export default function Team() {
  const { isAdmin, user } = useAuth();
  const { data, loading, error, refresh } = useApi("/users");
  const [addOpen, setAddOpen] = useState(false);
  const [form, setForm] = useState({ full_name: "", email: "", password: "", role: "team_member", title: "" });
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");
  const [actionError, setActionError] = useState("");

  const groups = useMemo(() => {
    const rows = data || [];
    return ROLES.map((role) => ({ role, people: rows.filter((person) => person.role === role) })).filter(
      (group) => group.people.length > 0
    );
  }, [data]);

  async function createUser(event) {
    event.preventDefault();
    setBusy(true);
    setFormError("");
    try {
      await api.post("/users", form);
      setAddOpen(false);
      setForm({ full_name: "", email: "", password: "", role: "team_member", title: "" });
      refresh();
    } catch (err) {
      setFormError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function changeRole(person, role) {
    setActionError("");
    try {
      await api.patch(`/users/${person.id}`, { role });
      refresh();
    } catch (err) {
      setActionError(apiError(err));
    }
  }

  async function toggleActive(person) {
    setActionError("");
    try {
      await api.patch(`/users/${person.id}`, { is_active: !person.is_active });
      refresh();
    } catch (err) {
      setActionError(apiError(err));
    }
  }

  if (loading) return <Loading label="Loading team…" />;

  return (
    <div>
      <PageHeader
        eyebrow="Workspace"
        title="Team management"
        description="Roles decide what a person can see and approve. Permissions are enforced by the API, not only by the interface."
        actions={
          isAdmin && (
            <button type="button" className="btn-primary" onClick={() => setAddOpen(true)}>
              <Plus size={15} /> Add teammate
            </button>
          )
        }
      />

      <ErrorBanner message={error || actionError} onRetry={refresh} />

      {!isAdmin && (
        <Notice tone="slate" className="mb-4">
          Only admins can add people or change roles. This directory is read-only for your role.
        </Notice>
      )}

      <Card className="mb-5">
        <CardHeader title="Role model" description="Enforced in the backend on every request" />
        <div className="grid gap-4 px-5 py-4 sm:grid-cols-2 lg:grid-cols-4">
          {ROLES.map((role) => (
            <div key={role} className="rounded-lg border border-ink-200 p-3">
              <div className="flex items-center gap-1.5 text-sm font-semibold text-ink-800">
                <ShieldCheck size={14} className="text-brand-500" /> {ROLE_LABELS[role]}
              </div>
              <p className="mt-1 text-xs leading-relaxed text-ink-500">{ROLE_DESCRIPTION[role]}</p>
            </div>
          ))}
        </div>
      </Card>

      {groups.length === 0 ? (
        <EmptyState icon={Users} title="No team members" />
      ) : (
        <div className="space-y-5">
          {groups.map((group) => (
            <Card key={group.role} className="overflow-hidden">
              <CardHeader
                title={`${ROLE_LABELS[group.role]} (${group.people.length})`}
                description={ROLE_DESCRIPTION[group.role]}
              />
              <div className="divide-y divide-ink-100">
                {group.people.map((person) => (
                  <div key={person.id} className="flex flex-col gap-3 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                    <div className="flex items-center gap-3">
                      <span className="grid h-9 w-9 place-items-center rounded-full bg-brand-50 text-xs font-semibold text-brand-700">
                        {initials(person.full_name)}
                      </span>
                      <div>
                        <div className="flex items-center gap-2">
                          <p className="text-sm font-medium text-ink-800">{person.full_name}</p>
                          {person.id === user?.id && <Badge tone="indigo">You</Badge>}
                          {!person.is_active && <Badge tone="red">Disabled</Badge>}
                        </div>
                        <p className="flex items-center gap-1 text-xs text-ink-500">
                          <Mail size={11} /> {person.email}
                          {person.title && <span className="text-ink-400">· {person.title}</span>}
                        </p>
                      </div>
                    </div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[11px] text-ink-400">Joined {fmtDate(person.created_at)}</span>
                      {isAdmin && person.id !== user?.id ? (
                        <>
                          <select
                            className="input w-40 py-1 text-xs"
                            value={person.role}
                            onChange={(event) => changeRole(person, event.target.value)}
                          >
                            {ROLES.map((role) => (
                              <option key={role} value={role}>
                                {ROLE_LABELS[role]}
                              </option>
                            ))}
                          </select>
                          <button type="button" className="btn-secondary px-2 py-1 text-[11px]" onClick={() => toggleActive(person)}>
                            <UserCog size={13} /> {person.is_active ? "Disable" : "Enable"}
                          </button>
                        </>
                      ) : (
                        <Badge tone="slate">{ROLE_LABELS[person.role]}</Badge>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal
        open={addOpen}
        onClose={() => setAddOpen(false)}
        title="Add teammate"
        description="They can sign in immediately with the password you set."
        footer={
          <>
            <button type="button" className="btn-secondary" onClick={() => setAddOpen(false)}>
              Cancel
            </button>
            <button type="submit" form="user-form" className="btn-primary" disabled={busy}>
              {busy ? "Creating…" : "Create account"}
            </button>
          </>
        }
      >
        <form id="user-form" onSubmit={createUser} className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name">
            <input
              className="input"
              required
              value={form.full_name}
              onChange={(event) => setForm({ ...form, full_name: event.target.value })}
            />
          </Field>
          <Field label="Email">
            <input
              className="input"
              type="email"
              required
              value={form.email}
              onChange={(event) => setForm({ ...form, email: event.target.value })}
            />
          </Field>
          <Field label="Temporary password" hint="At least 8 characters.">
            <input
              className="input"
              type="text"
              required
              minLength={8}
              value={form.password}
              onChange={(event) => setForm({ ...form, password: event.target.value })}
            />
          </Field>
          <Field label="Role">
            <select className="input" value={form.role} onChange={(event) => setForm({ ...form, role: event.target.value })}>
              {ROLES.map((role) => (
                <option key={role} value={role}>
                  {ROLE_LABELS[role]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Job title" className="sm:col-span-2">
            <input
              className="input"
              placeholder="Backend Engineer"
              value={form.title}
              onChange={(event) => setForm({ ...form, title: event.target.value })}
            />
          </Field>
          {formError && <p className="sm:col-span-2 text-sm text-rose-600">{formError}</p>}
        </form>
      </Modal>
    </div>
  );
}
