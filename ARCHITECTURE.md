# Architecture — AI Project Manager Agent

## 1. Requirements breakdown

| Requirement | Implementation | Where |
|---|---|---|
| Transcript ingestion (audio, text files, Teams) | TXT/VTT/SRT/MD parser, paste endpoint, multipart upload, optional Whisper transcription, Graph connector | `agents/transcript.py`, `routers/meetings.py`, `services/integrations/teams.py` |
| Meeting minutes & decisions | Summary draft + decision drafts with evidence | `agents/meeting_agent.py` |
| Action item extraction | Rule-based detection, owner resolution, priority, Jira linking | `agents/action_item_agent.py`, `agents/heuristics.py` |
| Relative date conversion | Anchored to `meeting_date`; today/tomorrow/EOD/EOW/EOM/weekday/in-N/ordinal/month-day | `agents/dates.py` |
| Risk/issue log | Four kinds, severity/likelihood, fingerprint dedupe, updates existing entry | `agents/risk_agent.py` |
| Scope change detection | Additive-language detection, exact quote, impact only when transcript supports it | `agents/scope_agent.py` |
| Jira/GitHub analysis | Issue cache, activity matching, mismatch suggestions with confidence | `agents/integration_agent.py`, `agents/matching.py` |
| Project status & sponsor report | Progress, overdue, blocked, deadline risk, health, recommendations | `agents/status_agent.py` |
| LangGraph orchestration | State graph, sequential fallback, reported in API/UI | `agents/orchestrator.py` |
| Human approval workflow | Review queue, edit/approve/reject/retry/bulk, approval records | `services/approval.py`, `routers/drafts.py` |
| Jira writes on approval | Create issue / transition, idempotency ledger | `services/integrations/jira.py` |
| Role-based access | Four roles, project scoping, private meeting rules | `permissions.py`, `deps.py` |
| Deadline alerts | Overdue, due soon, target-date risk, pending approvals, failures | `services/dashboard.py` |
| Change history | Append-only audit entries for every mutation | `services/history.py` |
| Private meetings | Guarded at listing, fetch, analysis, LLM boundary | `routers/meetings.py`, `services/analysis.py` |
| Notifications | Created only inside approved apply paths | `services/notifications.py` |
| MCP | Real JSON-RPC client + registry + admin health | `services/integrations/mcp.py` |

## 2. System architecture

```
┌──────────────────────────── React (Vite, Tailwind) ───────────────────────────┐
│ Login · Dashboard · Projects · Meetings · Transcript · Analysis · Action items │
│ Risks · Scope · Review queue · Jira · GitHub · Alerts · History · Team · Setup │
└──────────────────────────────────┬────────────────────────────────────────────┘
                                   │ Bearer JWT / JSON / multipart
┌──────────────────────────────────▼────────────────────────────────────────────┐
│ FastAPI                                                                       │
│  routers ── auth, users, projects, meetings, drafts, work items, integrations, │
│             dashboard/alerts/history/notifications/settings                   │
│  deps    ── JWT authentication · role guards · project scoping                 │
│  services── analysis · approval · sync · dashboard · alerts · history · notify │
└───────┬─────────────────────────────┬─────────────────────────────────────────┘
        │                             │
┌───────▼──────────────┐   ┌──────────▼──────────────────────────────────────┐
│ Agent layer          │   │ Integration adapters                            │
│  LangGraph StateGraph│   │  JiraAdapter   ── live REST / mock dataset      │
│  meeting → actions → │   │  GitHubAdapter ── live REST / mock dataset      │
│  risks → scope →     │   │  TeamsAdapter  ── Graph API / disabled          │
│  jira/github → status│   │  MCPRegistry   ── JSON-RPC streamable HTTP      │
│  → evidence validate │   │  mode is explicit and surfaced in the UI        │
└───────┬──────────────┘   └──────────┬──────────────────────────────────────┘
        │                             │
┌───────▼─────────────────────────────▼───────────────────────────────────────┐
│ SQLAlchemy 2 models — SQLite locally, PostgreSQL via DATABASE_URL            │
└──────────────────────────────────────────────────────────────────────────────┘
```

## 3. Agent workflow

LangGraph state: `context`, `pending` (reducer-accumulated drafts), `drafts` (validated),
`validation`, `engine`, feature flags.

```
START
 └─ meeting_analysis      summary + decisions (LLM prose if configured, deterministic otherwise)
     └─ action_items      owners/dates/Jira suggestions
         └─ risks         risk/assumption/issue/dependency + dedupe
             └─ scope_changes
                 └─ jira_github    status suggestions + mismatch/uncertain flags
                     └─ project_status
                         └─ evidence_validation
                             └─ END
```

Each node produces plain dicts so the graph is serialisable and testable without a database.
`validate_drafts` runs Pydantic validation plus transcript quote verification. Invalid drafts are
counted in `validation.errors` and never persisted.

Fallback: if LangGraph is unavailable, `_sequential` runs the same nodes in order; the API returns
`orchestration: "sequential"`.

## 4. Evidence model

- A draft stores `evidence_quote`, `evidence_line_ids` and a validation note list.
- Quotes are normalised (lowercase, punctuation stripped, whitespace collapsed) and matched against
  one line, then a 2–3 line window, then a high token-overlap fallback (≥ 0.8).
- `find_evidence` returns the transcript line ids; approval re-validates the quote against the
  meeting's stored lines before any write.
- Integration-derived drafts (`jira_status`) have no transcript quote by design; the UI states that
  they come from Jira/GitHub data. `project_status` is computed from tracked work.

## 5. Database schema

19 tables, all with foreign keys, timestamps and relationships where needed.

| Table | Purpose | Key columns |
|---|---|---|
| `organisations` | tenant | name, slug |
| `users` | people | org FK, email unique, role, password hash |
| `projects` | delivery projects | org FK, key, scope_statement, health, target_date, jira_project_key, github_repo |
| `project_members` | membership + project role | unique (project, user) |
| `meetings` | meetings | project FK, date, source, is_private, status, analysis_engine |
| `transcript_lines` | parsed lines | meeting FK, line_number, speaker, timestamps, text |
| `decisions` | approved decisions | project/meeting FK, evidence |
| `action_items` | approved work | owner FK, due_date, source, jira key, source_draft_id unique |
| `risks` | risk log | kind, severity, fingerprint, status, evidence |
| `scope_change_requests` | scope proposals | transcript_quote, impact_supported, decision |
| `ai_drafts` | agent output | project/meeting FK, type, payload JSON, status, confidence, evidence, idempotency_key unique |
| `approval_records` | who did what | draft FK, approver FK, action, before/after JSON |
| `change_history` | append-only audit | entity, action, actor, before/after, source |
| `jira_issues` | issue cache | unique (project, issue_key), status, source |
| `github_activity` | activity cache | unique (project, kind, external_id), match key/confidence/status |
| `notifications` | in-app messages | user FK, dedupe_key unique, read_at |
| `integrations` | connector state | unique (org, provider), mode, status, last_error |
| `integration_operations` | idempotency ledger | idempotency_key unique, provider, result JSON |
| `private_meeting_settings` | per-project privacy policy | retention_days, allow_transcript_processing |

Indexes: user email, draft status, transcript meeting, notification user, risk fingerprint,
activity match keys.

## 6. Frontend page structure

```
/login
/dashboard                      portfolio KPIs, charts, approvals, alerts, GitHub feed
/projects                       cards + create modal (managers)
/projects/:id                   overview, work, meetings, risks, scope, integrations, team
/meetings                       transcript list, analyse, private toggle
/meetings/upload                file upload / paste, privacy toggle
/meetings/:id                   transcript viewer with timestamps + evidence context
/meetings/:id/analysis          grouped drafts, validation, confidence, evidence
/action-items                   filters, inline status updates, evidence modal
/risks                          kind filters, severity, status updates
/scope-changes                  quote + impact, approve/reject decision
/review-queue                   draft list, structured editor, approve/reject/retry/bulk
/integrations/jira              connector state, sync, issues, mismatch signals
/integrations/github            connector state, sync, activity and match confidence
/alerts                         deadline alerts + notification inbox
/history                        audit table with before/after inspector
/team                           directory, role model, admin user management
/settings                       AI engine, privacy, integrations, MCP, permissions
```

Shared components: `Layout` (dark sidebar, role-filtered nav, notification bell), `ui.jsx`
(badges, cards, stats, modal, toggle, confidence meter), `DataTable`, `Evidence`, auth context and
`useApi` data hook.

## 7. Backend folder structure

```
backend/app/
├── main.py            app assembly, middleware, static serving
├── config.py          pydantic-settings, connector readiness helpers
├── database.py        engine/session/Base, SQLite vs Postgres
├── models.py          19 SQLAlchemy models
├── schemas.py         REST contracts
├── schemas_ai.py      structured AI output models + registry
├── security.py        PBKDF2 + JWT
├── permissions.py     RBAC policy functions
├── deps.py            current user, role guards, project access
├── seed.py            demo org/projects/transcripts/Jira/GitHub
├── migrate.py         versioned migration runner
├── agents/
│   ├── transcript.py  text/VTT/SRT parsing, speaker detection
│   ├── dates.py       relative date resolution
│   ├── evidence.py    quote normalisation and line matching
│   ├── matching.py    GitHub↔Jira confidence scoring
│   ├── heuristics.py  extraction engine (actions, decisions, risks, scope)
│   ├── llm.py         OpenAI/Bedrock provider abstraction
│   ├── context.py     DB → plain analysis context
│   ├── meeting_agent.py · action_item_agent.py · risk_agent.py
│   ├── scope_agent.py · integration_agent.py · status_agent.py
│   └── orchestrator.py LangGraph state graph + sequential fallback
├── routers/           auth, users, projects, meetings, drafts, work_items,
│                      integrations, misc (dashboard/alerts/history/notifications/settings)
└── services/
    ├── analysis.py    sync → agents → validated draft persistence
    ├── approval.py    edit/approve/reject/retry + apply handlers + notifications
    ├── sync.py        Jira/GitHub cache sync
    ├── dashboard.py   scoped aggregation + alerts
    ├── history.py     audit writer
    ├── notifications.py
    └── integrations/  base, jira, github, teams, mcp
```

## 8. Approval sequence (runtime)

1. `POST /api/meetings/{id}/analyze` (manager only) → private check → optional Jira/GitHub sync →
   build context → LangGraph → validate → persist drafts (`pending`), supersede old pending drafts.
2. Manager opens `/review-queue`; `GET /api/drafts` returns drafts for the organisation.
3. Edit: `PATCH /api/drafts/{id}` re-validates the full payload and records an `edit` approval.
4. Approve: `POST /api/drafts/{id}/approve`
   - re-validate payload + quote,
   - apply by type, writing through the idempotency ledger for Jira,
   - set `approved`, `applied_entity_*`, `applied_at`,
   - append `approval_records` + `change_history`,
   - notify affected users only now.
5. Failure: draft becomes `failed` with the provider message and HTTP 502; retry re-runs the same
   draft id, reusing the idempotency key.
6. Reject: `POST /api/drafts/{id}/reject` records the decision; nothing is created.

## 9. 24-hour implementation priority

| Hours | Work |
|---|---|
| 0–1 | PRD breakdown, architecture, schema design, project skeleton |
| 1–3 | Models, migrations, seed data, JWT auth, RBAC, project/member CRUD |
| 3–5 | Transcript ingestion + parsing + relative dates + evidence engine |
| 5–8 | Six agents + structured output validation |
| 8–10 | LangGraph orchestration, analysis persistence, review queue API |
| 10–12 | Approval engine, Jira/GitHub adapters, idempotency, notifications, history |
| 12–15 | React shell, dashboard, projects, meetings, analysis pages |
| 15–17 | Review queue UI, action items, risks, scope, alerts, history |
| 17–19 | Jira/GitHub/settings/team pages, role-aware navigation |
| 19–21 | Tests (extraction, dates, evidence, matching, RBAC, privacy, E2E) |
| 21–23 | README, architecture, write-up, demo script, Docker, polish |
| 23–24 | End-to-end verification, screenshot/demo, handover notes |

The actual build followed a similar order, with testing concentrated on the backend pipeline and one
production build check for the frontend.

## 10. Testing strategy

`backend/tests` (56 tests, all passing):

- `test_transcript.py` — speakers, timestamps, VTT, label filtering, 10 relative-date cases,
  missing dates, evidence matching including multi-line quotes.
- `test_extraction.py` — owner resolution, named assignment, missing owner/due date, relative dates,
  risk kinds, dedupe → update, scope quote and honest impact, decision rationale.
- `test_matching.py` — explicit key confidence, keyword coverage, unrelated activity, status mapping.
- `test_api.py` — health, auth, RBAC (create project/user, sponsor read-only, team-member scoping),
  dashboard shape, alerts, integration status, drafts manager-only, settings secret-free.
- `test_workflow.py` — upload → analyse → evidence assertions → approve → Jira mock issue →
  idempotent re-approval → notification after approval → history → rejection leaves no record;
  edit-then-approve; private meeting 409/404; tampered evidence → 422.

Frontend verification: `vite build` succeeds. No browser click-through test suite is included.

## 11. Assumptions

- One organisation per installation is seeded; the schema supports multiple organisations.
- Project managers can see all projects in their organisation; team members and sponsors only the
  projects they belong to.
- "Private" means excluded from AI and hidden from non-managers; it is not encryption at rest.
- Approval is per draft; bulk approval is a convenience over the same guarded path.
- Scope change approval records a decision; it does not automatically rewrite the scope statement.
- Jira status writes require the target transition to exist in the Jira workflow.
