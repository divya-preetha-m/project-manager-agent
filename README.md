# AI Project Manager Agent

A working, approval-gated project management agent. It ingests meeting transcripts, extracts
decisions, action items, risks and scope changes, reconciles Jira and GitHub activity, and drafts
status reports. **Nothing is written to Jira and no one is notified until a project manager approves
each draft**, and every draft is tied to the transcript line that supports it.

> Note: the master prompt referenced an attached PRD, but no document was included in the workspace.
> The requirements were taken from the prompt itself (13 features, 6 agents, 4 roles, 17 pages).

---

## 1. What is implemented

| # | Feature | Status |
|---|---------|--------|
| 1 | Meeting transcript ingestion (TXT / VTT / SRT / MD, paste, audio when Whisper is configured) | ✅ |
| 2 | Meeting minutes, summaries and decision generation | ✅ |
| 3 | Action item extraction with owner + due date, relative dates anchored to meeting date | ✅ |
| 4 | Risk / assumption / issue / dependency log with merge-instead-of-duplicate updates | ✅ |
| 5 | Scope change detection against the agreed scope, with exact quotation and honest impact | ✅ |
| 6 | Jira status suggestions, GitHub↔Jira matching with confidence scores | ✅ |
| 7 | Human review queue (edit, approve, reject, bulk approve, retry) | ✅ |
| 8 | Approved Jira writes (create issue, transition status) with idempotency ledger | ✅ |
| 9 | Role-based dashboards (PM, team member, sponsor, admin) enforced server-side | ✅ |
| 10 | Deadline alerts and in-app notifications (post-approval only) | ✅ |
| 11 | Complete change history with actor, timestamps, before/after | ✅ |
| 12 | Private meeting protection (excluded from listings, agents, LLM calls) | ✅ |
| 13 | GitHub code progress tracking and mismatch detection | ✅ |

Six agents run through a LangGraph graph: meeting analysis → action items → risks → scope changes →
Jira/GitHub consistency → project status → evidence validation.

---

## 2. Stack

- **Frontend:** React 18, Vite, JavaScript, Tailwind CSS, React Router, Axios, Recharts, Lucide.
- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, JWT auth, PyJWT.
- **AI:** deterministic extraction engine by default; provider abstraction for OpenAI or Amazon
  Bedrock (structured JSON, validated); **LangGraph** orchestration (falls back to a sequential
  runner if the package is unavailable).
- **Database:** SQLite for zero-config local development; PostgreSQL supported via `DATABASE_URL`
  (`postgresql+psycopg://…`). `pgvector` is not needed because no semantic search is performed.
- **Integrations:** Jira Cloud REST v3, GitHub REST, Microsoft Graph (Teams transcripts), MCP
  client (JSON-RPC over streamable HTTP).

### Why these choices

- **SQLite default + PostgreSQL ready.** The schema is plain relational; Postgres is a one-variable
  switch, and `psycopg` is already in `requirements.txt`. This avoids a mandatory database install
  for the reviewer while keeping production viable.
- **Deterministic engine as the default AI.** It never invents owners or dates and makes every test
  reproducible. Adding an LLM key upgrades only the summary generation; extraction stays
  evidence-validated. No API key is required to run the application.
- **Mock adapters are explicit.** Connectors expose `mode=mode|mock` and `source=mock` on every
  row, and the UI displays a development-mode banner. No mock data is presented as live data.

---

## 3. Quick start (Windows, Git Bash — the tested path)

Prerequisites: Python 3.11–3.13, Node 18+.

```bash
# from the repository root
py -3.13 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt

# optional configuration (safe defaults work without it)
cp backend/.env.example backend/.env

# terminal 1 — API on http://127.0.0.1:8000
cd backend
../.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```bash
# terminal 2 — UI on http://127.0.0.1:5173
cd frontend
npm install
npm run dev
```

Open <http://127.0.0.1:5173>. API docs: <http://127.0.0.1:8000/docs>.

On macOS/Linux use `python3 -m venv .venv`, `source .venv/bin/activate`, then
`uvicorn app.main:app --reload`.

### Demo accounts (seeded automatically on first start)

| Role | Email | Password |
|------|-------|----------|
| Project Manager | `pm@demo.io` | `demo1234` |
| Team Member | `dev@demo.io` | `demo1234` |
| Team Member | `marcus@demo.io` | `demo1234` |
| Sponsor | `sponsor@demo.io` | `demo1234` |
| Admin | `admin@demo.io` | `demo1234` |

The seed creates **Northwind Labs**, two projects, two transcripts, Jira issues and GitHub activity
in the `mock` adapters. Delete `backend/pm_agent.db` to reseed.

### Tests

```bash
cd backend
../.venv/Scripts/python.exe -m pytest -q      # 56 tests
cd ../frontend && npm run build               # production build check
```

### Streamlit UI (single process)

`streamlit_app.py` is a Streamlit front end that imports the backend package **in-process**, so the
same RBAC checks, evidence validation and approval engine drive the UI — approving a draft in
Streamlit performs the identical Jira write / notification path as `POST /api/drafts/{id}/approve`.
It is also the deployment target for Streamlit Community Cloud.

```bash
# from the repository root, using the same virtualenv
./.venv/Scripts/python.exe -m streamlit run streamlit_app.py     # http://127.0.0.1:8501
```

### Deploy to Streamlit Cloud

Streamlit Community Cloud installs the root `requirements.txt` (which pulls in
`backend/requirements.txt`) and runs `streamlit_app.py` as a single process — no separate API host,
no secrets required.

1. Open <https://share.streamlit.io> and click **Continue to sign-in**, then authorize with GitHub.
2. **Create app** → **Deploy a public app from GitHub**.
3. Use these exact values:

| Field | Value |
|-------|-------|
| Repository | `divya-preetha-m/project-manager-agent` |
| Branch | `main` |
| Main file path | `streamlit_app.py` |
| Python version (Advanced settings) | `3.13` (`3.12` also works) |
| Secrets | none — leave empty |

4. Click **Deploy!** and wait for *Installing dependencies* → *Booting app*. Build logs live under
   **Manage app** if anything fails.

Sign in with the seeded accounts from the table above — `pm@demo.io` / `demo1234` is the project
manager, the only role that can reach the review queue and approve a draft.

> On Community Cloud the SQLite file is ephemeral: the demo data reseeds on every restart and
> approvals made in a session are not permanent. Point `DATABASE_URL` at Postgres (the `psycopg`
> driver is already installed) if you need durable state.

---

## 4. Repository layout

```
.
├── backend/
│   ├── app/
│   │   ├── main.py               FastAPI app, CORS, logging, static frontend serving
│   │   ├── config.py             environment settings (pydantic-settings)
│   │   ├── database.py           engine, session, SQLite/Postgres switch
│   │   ├── models.py             all 19 relational models
│   │   ├── schemas.py            API contracts
│   │   ├── schemas_ai.py         structured AI output validation
│   │   ├── security.py           PBKDF2 hashing + JWT
│   │   ├── permissions.py        RBAC rules (backend-enforced)
│   │   ├── deps.py               auth / role / project dependencies
│   │   ├── seed.py               demo dataset
│   │   ├── migrate.py            versioned migration runner
│   │   ├── agents/               6 agents, LangGraph orchestrator, evidence, dates, matching, LLM
│   │   ├── routers/              auth, users, projects, meetings, drafts, work items, integrations, misc
│   │   └── services/             analysis, approval, sync, dashboard, alerts, history, notifications, connectors
│   ├── tests/                    56 pytest tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── components/           layout, UI kit, table, evidence
│       ├── context/              auth
│       ├── hooks/                data fetching
│       ├── pages/                17 pages
│       └── lib/                  formatting and status tones
├── docker-compose.yml
├── ARCHITECTURE.md               requirements breakdown, schema, workflows, 24-hour plan
├── WRITEUP.md                    one-page technical write-up
├── DEMO.md                       one-minute demo script
└── README.md
```

---

## 5. The approval workflow

```
Transcript upload
  → parse lines (speaker, timestamp)
  → Meeting Analysis agent  (summary, decisions)
  → Action Item agent       (owner, due date, Jira link)
  → Risk & Issue agent      (risk/assumption/issue/dependency, dedupe)
  → Scope Change agent      (request + quotation + impact)
  → Jira + GitHub agent     (status suggestions, mismatch detection)
  → Project Status agent    (progress, health, sponsor report)
  → Evidence validation     (quotes must exist in the transcript)
  → Review queue (pending drafts)
  → PM edits / approves / rejects
  → Jira write (idempotent) + ActionItem / Risk / ScopeChange / Decision persisted
  → Notifications to affected users (only now)
  → Change history entry
```

Guarantees:

- **No writes before approval.** The review queue is the only path to Jira.
- **No notifications before approval.** `_notify_affected` runs inside `apply_draft`.
- **No duplicate Jira issues on retry.** `integration_operations.idempotency_key` is unique and
  `action_items.source_draft_id` is unique; re-approving returns the existing draft.
- **Approver recorded.** `approval_records` stores approver, action, before/after and note.
- **Integration failures are visible and retryable.** A failed draft becomes `failed` with the
  provider error; the queue offers *Retry integration*.
- **Evidence required.** A draft whose quote is not in the transcript is discarded during analysis
  and refused at approval time (`422`).

---

## 6. Configuration

Copy `backend/.env.example` to `backend/.env`. Nothing is required for local development.

| Variable | Purpose | Default |
|----------|---------|---------|
| `DATABASE_URL` | `sqlite:///./pm_agent.db` or `postgresql+psycopg://…` | SQLite |
| `SECRET_KEY` | JWT signing key — change in production | dev value |
| `AI_PROVIDER` | `heuristic` \| `openai` \| `bedrock` | `heuristic` |
| `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL` | Generative summaries | — |
| `AWS_REGION`, `BEDROCK_MODEL_ID` | Bedrock provider | — |
| `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN`, `JIRA_DEFAULT_PROJECT_KEY` | Live Jira | mock if incomplete |
| `GITHUB_TOKEN`, `GITHUB_OWNER`, `GITHUB_REPO` | Live GitHub | mock if incomplete |
| `TEAMS_TENANT_ID`, `TEAMS_CLIENT_ID`, `TEAMS_CLIENT_SECRET` | Teams Graph transcripts | transcript upload |
| `MCP_SERVERS` | JSON array `[{"name","url","token"}]` | `[]` |
| `SEED_DEMO_DATA` | Seed on first start | `true` |
| `ALLOWED_ORIGINS` | CORS origins | `http://localhost:5173,…` |

### Jira

1. Create an API token at <https://id.atlassian.com/manage-profile/security/api-tokens>.
2. Set `JIRA_BASE_URL=https://your-org.atlassian.net`, `JIRA_EMAIL`, `JIRA_API_TOKEN`.
3. Set the project's Jira key (project settings) or `JIRA_DEFAULT_PROJECT_KEY`.
4. Restart the API. The connector reports `live`; admins can verify with **Settings → Test connection**.
   Approved action items create a real issue; approved status drafts perform a real transition.

### GitHub

Set `GITHUB_TOKEN`, `GITHUB_OWNER`, `GITHUB_REPO`, then sync from the GitHub page. Activity is matched
to Jira with explicit-key matches at 0.97 confidence and keyword coverage in the 0.4–0.9 range;
below 0.4 it stays unmatched and 0.4–0.6 is marked *uncertain* for human review.

### Microsoft Teams

Graph app registration needs `OnlineMeetingTranscript.Read.All` (application) with admin consent.
Set the three `TEAMS_*` variables. Without them the connector is disabled and **transcript upload is
the supported path** — which is how the demo works.

### MCP

`MCP_SERVERS` entries are called over MCP streamable HTTP (`initialize`, `tools/list`, `tools/call`).
Admin → Settings shows server health and tool names. When nothing is configured the direct REST
adapters are used; no fake MCP server ships with the project.

---

## 7. Security and privacy

- Passwords: PBKDF2-SHA256 (240k iterations), never logged or returned.
- JWT bearer tokens (HS256) with configurable expiry; invalid/expired → 401.
- RBAC enforced in FastAPI dependencies and service layer, not in React.
- All project-scoped queries are filtered by organisation and membership; private meetings return
  404 to non-managers so their existence is not disclosed.
- Private meetings: no agent runs, no LLM call, no drafts, no notifications. Making a meeting
  private supersedes its pending drafts.
- Structured AI output is validated by Pydantic; invalid payloads are dropped and reported.
- Evidence quotes are normalised and matched against the stored transcript.
- Integration credentials never leave the environment; the API exposes only required variable
  names and connection status.
- Request logging records method, path, status, duration and request id — never transcript content.
- No customer data is used for model training (documented in `Settings → Privacy`).

---

## 8. Docker

Docker is not installed in this environment, so the compose stack is **provided but not executed
here**. It uses PostgreSQL and an nginx-served frontend that proxies `/api` to the API service.

```bash
cp backend/.env.example backend/.env
docker compose up --build
# UI http://127.0.0.1:8080 · API http://127.0.0.1:8000
```

---

## 9. Known limitations

- **Audio transcription** requires `AI_PROVIDER=openai` + `OPENAI_API_KEY`; otherwise audio upload
  returns a clear 415 and asks for a text transcript. No local Whisper model is bundled.
- **Teams transcript retrieval** needs Graph application permissions and an organiser id; the
  connector implements token acquisition, meeting listing and transcript download but is not
  exercised against a tenant in this environment.
- **MCP calls** are implemented but unverified without a configured server; the REST adapters are
  the working path.
- **pgvector / semantic search** is intentionally not used (not required by the current features).
- **Migrations** use a small versioned runner plus SQLAlchemy metadata rather than Alembic; the
  version table is `schema_migrations`.
- **Demo recording / live demo** — see `DEMO.md` for the one-minute click path; a recording depends
  on the reviewer's environment.
- Jira's *transition names* must match a status the project actually supports; the API returns the
  available transitions in the error message when a transition is unavailable.
- The frontend bundle is ~810 kB before gzip because Recharts is imported eagerly; acceptable for
  this scope, code splitting is the next optimisation.

---

## 10. Documentation

- [`ARCHITECTURE.md`](ARCHITECTURE.md) — requirements map, diagrams, schema, page map, 24-hour plan.
- [`WRITEUP.md`](WRITEUP.md) — one-page technical write-up.
- [`DEMO.md`](DEMO.md) — one-minute end-to-end demo script.
- API reference: `/docs` while the backend runs.
