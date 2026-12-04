import { useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, FileText, Lock, Sparkles, Upload, Wand2 } from "lucide-react";
import api, { apiError } from "../api/client";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../context/AuthContext";
import { Badge, Card, CardHeader, ErrorBanner, Field, Loading, Notice, PageHeader, Toggle } from "../components/ui";

function localDateTimeValue() {
  const now = new Date();
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
  return now.toISOString().slice(0, 16);
}

export default function MeetingUpload() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { isManager } = useAuth();
  const projects = useApi("/projects");
  const [mode, setMode] = useState("upload");
  const [form, setForm] = useState({
    project_id: params.get("project") || "",
    title: "",
    meeting_date: localDateTimeValue(),
    attendees: "",
    is_private: false,
  });
  const [file, setFile] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [created, setCreated] = useState(null);

  const selectedProject = useMemo(
    () => (projects.data || []).find((project) => String(project.id) === String(form.project_id)),
    [projects.data, form.project_id]
  );

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setCreated(null);
    try {
      let data;
      if (mode === "upload") {
        if (!file) throw new Error("Choose a transcript file to upload.");
        const body = new FormData();
        body.append("project_id", form.project_id);
        body.append("title", form.title);
        body.append("meeting_date", new Date(form.meeting_date).toISOString());
        body.append("is_private", String(form.is_private));
        body.append("attendees", form.attendees);
        body.append("file", file);
        const response = await api.post("/meetings/upload", body, {
          headers: { "Content-Type": "multipart/form-data" },
        });
        data = response.data;
      } else {
        if (text.trim().length < 20) throw new Error("Paste at least a few transcript lines.");
        const response = await api.post("/meetings", {
          project_id: Number(form.project_id),
          title: form.title,
          meeting_date: new Date(form.meeting_date).toISOString(),
          attendees: form.attendees.split(",").map((item) => item.trim()).filter(Boolean),
          is_private: form.is_private,
          source: "manual",
          transcript_text: text,
        });
        data = response.data;
      }
      setCreated(data);
    } catch (err) {
      setError(err?.message === "Choose a transcript file to upload." || err?.message?.startsWith("Paste")
        ? err.message
        : apiError(err));
    } finally {
      setBusy(false);
    }
  }

  async function analyzeNow() {
    if (!created) return;
    setBusy(true);
    setError("");
    try {
      await api.post(`/meetings/${created.id}/analyze`, {});
      navigate(`/meetings/${created.id}/analysis`);
    } catch (err) {
      setError(apiError(err));
    } finally {
      setBusy(false);
    }
  }

  if (projects.loading) return <Loading label="Loading projects…" />;

  return (
    <div className="mx-auto max-w-4xl">
      <Link to="/meetings" className="mb-4 inline-flex items-center gap-1.5 text-sm text-ink-500 hover:text-ink-800">
        <ArrowLeft size={15} /> Back to meetings
      </Link>
      <PageHeader
        eyebrow="Ingestion"
        title="Add a meeting transcript"
        description="Teams VTT, WebVTT, SRT or plain speaker lines. Timestamps and speakers are parsed and every drafted item must reference a transcript line."
      />

      <ErrorBanner message={error} />

      {created ? (
        <Card>
          <CardHeader
            title="Transcript accepted"
            description="Parsing completed. The next step runs the six agents — nothing is written anywhere until you approve each draft."
          />
          <div className="space-y-4 px-5 py-5">
            <div className="flex flex-wrap items-center gap-2 text-sm text-ink-700">
              <Badge tone="green">{created.line_count} lines parsed</Badge>
              <Badge tone="indigo">{created.attendees?.length || 0} participants</Badge>
              <Badge tone={created.is_private ? "purple" : "slate"}>{created.is_private ? "Private" : "Project visible"}</Badge>
              <span className="text-xs text-ink-500">{created.title}</span>
            </div>
            {created.is_private ? (
              <Notice tone="amber" icon={Lock}>
                This meeting is private, so AI analysis is disabled by policy. Make it non-private from the meetings list if
                the project team should see it.
              </Notice>
            ) : (
              <Notice tone="blue" icon={Wand2}>
                Analysis creates pending drafts for action items, risks, scope changes, decisions, Jira status suggestions and
                a project status report. All of them wait in the review queue.
              </Notice>
            )}
            <div className="flex flex-wrap gap-2">
              <Link to={`/meetings/${created.id}`} className="btn-secondary">
                <FileText size={15} /> View transcript
              </Link>
              <Link to="/meetings" className="btn-secondary">
                Meetings list
              </Link>
              {isManager && !created.is_private && (
                <button type="button" className="btn-primary" onClick={analyzeNow} disabled={busy}>
                  <Sparkles size={15} /> {busy ? "Running agents…" : "Run AI analysis"}
                </button>
              )}
              <button
                type="button"
                className="btn-ghost"
                onClick={() => {
                  setCreated(null);
                  setFile(null);
                  setText("");
                }}
              >
                Add another
              </button>
            </div>
          </div>
        </Card>
      ) : (
        <form onSubmit={submit} className="space-y-4">
          <Card>
            <CardHeader title="Meeting details" description="The meeting date anchors relative dates such as “by Friday”." />
            <div className="grid gap-4 px-5 py-5 sm:grid-cols-2">
              <Field label="Project">
                <select
                  required
                  className="input"
                  value={form.project_id}
                  onChange={(event) => setForm({ ...form, project_id: event.target.value })}
                >
                  <option value="">Select a project…</option>
                  {(projects.data || []).map((project) => (
                    <option key={project.id} value={project.id}>
                      {project.name} ({project.key})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Meeting title">
                <input
                  required
                  className="input"
                  placeholder="Weekly delivery sync"
                  value={form.title}
                  onChange={(event) => setForm({ ...form, title: event.target.value })}
                />
              </Field>
              <Field label="Meeting date & time">
                <input
                  required
                  type="datetime-local"
                  className="input"
                  value={form.meeting_date}
                  onChange={(event) => setForm({ ...form, meeting_date: event.target.value })}
                />
              </Field>
              <Field label="Attendees" hint="Comma separated (optional; parsed speakers are added).">
                <input
                  className="input"
                  placeholder="Anand Rao, Priya Sharma"
                  value={form.attendees}
                  onChange={(event) => setForm({ ...form, attendees: event.target.value })}
                />
              </Field>
              {selectedProject?.scope_statement && (
                <div className="sm:col-span-2 rounded-lg border border-ink-200 bg-ink-50 px-3 py-2 text-xs text-ink-600">
                  <span className="font-semibold">Agreed scope:</span> {selectedProject.scope_statement}
                </div>
              )}
              {isManager && (
                <div className="sm:col-span-2">
                  <Toggle
                    checked={form.is_private}
                    onChange={(value) => setForm({ ...form, is_private: value })}
                    label="Private meeting"
                    description="Private meetings are excluded from every agent, never sent to a model provider and hidden from team members and sponsors."
                  />
                </div>
              )}
            </div>
          </Card>

          <Card>
            <div className="flex items-center gap-2 border-b border-ink-100 px-5 py-3">
              {[
                { key: "upload", label: "Upload file", icon: Upload },
                { key: "paste", label: "Paste transcript", icon: FileText },
              ].map((item) => (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setMode(item.key)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    mode === item.key ? "bg-brand-50 text-brand-700" : "text-ink-500 hover:bg-ink-100"
                  }`}
                >
                  <item.icon size={14} /> {item.label}
                </button>
              ))}
            </div>
            <div className="px-5 py-5">
              {mode === "upload" ? (
                <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-ink-200 px-6 py-10 text-center transition hover:border-brand-300 hover:bg-brand-50/30">
                  <Upload size={22} className="mb-2 text-ink-400" />
                  <span className="text-sm font-medium text-ink-700">
                    {file ? file.name : "Choose a .txt, .vtt, .srt or .md transcript"}
                  </span>
                  <span className="mt-1 text-xs text-ink-500">
                    Max 2 MB. Audio files are only accepted when a Whisper transcription key is configured.
                  </span>
                  <input
                    type="file"
                    className="hidden"
                    accept=".txt,.vtt,.srt,.md,.text,audio/*"
                    onChange={(event) => setFile(event.target.files?.[0] || null)}
                  />
                </label>
              ) : (
                <Field label="Transcript" hint="One line per utterance, e.g. [00:00:05] Priya Sharma: I will finish the migration by Friday.">
                  <textarea
                    className="input min-h-[220px] font-mono text-xs leading-relaxed"
                    placeholder={"[00:00:05] Anand Rao: Good morning everyone.\n[00:00:20] Priya Sharma: I will finish the payments migration by Friday."}
                    value={text}
                    onChange={(event) => setText(event.target.value)}
                  />
                </Field>
              )}
            </div>
          </Card>

          <div className="flex justify-end gap-2">
            <Link to="/meetings" className="btn-secondary">
              Cancel
            </Link>
            <button type="submit" className="btn-primary" disabled={busy || !form.project_id}>
              {busy ? "Uploading…" : "Upload & parse transcript"}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
