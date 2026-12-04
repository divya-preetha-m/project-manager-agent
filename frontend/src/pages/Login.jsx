import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ArrowRight, CheckCircle2, Lock, ShieldCheck, Sparkles } from "lucide-react";
import { apiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { Field } from "../components/ui";

const DEMO_ACCOUNTS = [
  { role: "Project Manager", email: "pm@demo.io", note: "Approvals, risks, scope" },
  { role: "Team Member", email: "dev@demo.io", note: "Own action items" },
  { role: "Sponsor", email: "sponsor@demo.io", note: "Read-only progress" },
  { role: "Admin", email: "admin@demo.io", note: "Integrations & people" },
];

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("pm@demo.io");
  const [password, setPassword] = useState("demo1234");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event?.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
      navigate(location.state?.from || "/dashboard", { replace: true });
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <div className="relative hidden overflow-hidden bg-ink-900 px-12 py-14 text-white lg:flex lg:flex-col">
        <div className="absolute -left-24 top-10 h-72 w-72 rounded-full bg-brand-600/30 blur-3xl" />
        <div className="absolute bottom-0 right-0 h-80 w-80 rounded-full bg-sky-500/20 blur-3xl" />

        <div className="relative flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-gradient-to-br from-brand-400 to-brand-600 shadow-lg shadow-brand-900/40">
            <Sparkles size={20} />
          </span>
          <div>
            <p className="text-sm font-semibold">Atlas PM</p>
            <p className="text-xs text-ink-400">AI Project Manager Agent</p>
          </div>
        </div>

        <div className="relative mt-20 max-w-lg">
          <p className="mb-3 text-[11px] font-semibold uppercase tracking-[0.2em] text-brand-300">
            Meeting intelligence, under human control
          </p>
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">
            Turn meeting noise into approved, traceable delivery work.
          </h1>
          <p className="mt-5 text-sm leading-relaxed text-ink-300">
            Six specialised agents read your transcripts, reconcile Jira and GitHub, and draft action
            items, risks and status updates. Every draft carries the transcript line that supports it —
            and nothing reaches Jira until a project manager approves it.
          </p>

          <ul className="mt-8 space-y-3 text-sm text-ink-200">
            {[
              "Evidence-linked drafts, never invented owners or dates",
              "Human approval gate before any Jira write or notification",
              "Private meetings excluded from every agent and model call",
              "Full change history with approver, timestamp and diff",
            ].map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <CheckCircle2 size={16} className="mt-0.5 shrink-0 text-emerald-400" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="relative mt-auto flex items-center gap-2 text-xs text-ink-400">
          <Lock size={13} /> No customer data is used for model training.
        </div>
      </div>

      <div className="flex items-center justify-center px-5 py-12">
        <div className="w-full max-w-md">
          <div className="mb-8 lg:hidden">
            <div className="flex items-center gap-2">
              <span className="grid h-9 w-9 place-items-center rounded-lg bg-brand-600 text-white">
                <Sparkles size={18} />
              </span>
              <span className="text-sm font-semibold text-ink-900">Atlas PM</span>
            </div>
          </div>

          <h2 className="text-2xl font-semibold tracking-tight text-ink-900">Sign in</h2>
          <p className="mt-1 text-sm text-ink-500">Use your workspace account to continue.</p>

          <form onSubmit={submit} className="mt-7 space-y-4">
            <Field label="Work email">
              <input
                className="input"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                required
              />
            </Field>
            <Field label="Password">
              <input
                className="input"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                required
              />
            </Field>
            {error && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
                {error}
              </div>
            )}
            <button type="submit" disabled={busy} className="btn-primary w-full">
              {busy ? "Signing in…" : "Sign in"}
              <ArrowRight size={16} />
            </button>
          </form>

          <div className="mt-8 rounded-xl border border-ink-200 bg-white p-4">
            <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-ink-500">
              <ShieldCheck size={14} className="text-emerald-500" /> Demo accounts
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.email}
                  type="button"
                  onClick={() => {
                    setEmail(account.email);
                    setPassword("demo1234");
                  }}
                  className="rounded-lg border border-ink-200 px-3 py-2 text-left transition hover:border-brand-300 hover:bg-brand-50/50"
                >
                  <p className="text-xs font-semibold text-ink-800">{account.role}</p>
                  <p className="truncate text-[11px] text-ink-500">{account.email}</p>
                  <p className="text-[10px] text-ink-400">{account.note}</p>
                </button>
              ))}
            </div>
            <p className="mt-3 text-[11px] text-ink-400">
              All demo accounts use the password <span className="font-mono text-ink-600">demo1234</span>.
              These accounts exist only in the local seeded database.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
