# One-page technical write-up

## The problem

Project managers lose decisions and commitments in meeting transcripts, then spend hours reconciling
what was said with what Jira and GitHub actually show. Generic "AI summarisers" make this worse
because they invent owners, dates and impact, and because a wrong action item becomes a wrong Jira
ticket.

## The approach

**Extract deterministically, generate carefully, and gate every write behind a human.**

1. **Evidence first.** Agents emit structured drafts, and every draft must carry a quote that exists
   in the stored transcript. Quotes are normalised and matched against one line, then a 2–3 line
   window, then a high token-overlap fallback. A draft that cannot be traced is discarded during
   analysis and refused again at approval time. Owners and due dates are never guessed: if the
   transcript does not say who or when, the field is empty and flagged.
2. **Relative dates are anchored.** "By Friday", "end of week", "the 15th" resolve against the
   meeting date, not the wall clock, so re-processing an old meeting produces the same result.
3. **Six agents, one graph.** A LangGraph state graph runs meeting analysis, action items, risks,
   scope changes, Jira/GitHub consistency and project status, then a validation node. Nodes operate
   on plain dictionaries, which makes them testable without a database. If LangGraph is missing the
   same nodes run sequentially and the response reports which orchestration was used.
4. **Provider abstraction, deterministic default.** Extraction is rule-based and reproducible; an
   OpenAI or Bedrock provider can add generative summary prose. Structured output is validated with
   Pydantic either way. The app is fully usable with no API key, and no transcript leaves the server
   unless an LLM is configured.
5. **Approval is the only write path.** Approving a draft persists the domain entity and, when
   configured, creates or transitions the Jira issue. Rejecting creates nothing. Editing re-validates
   the whole payload and records the before/after. Notifications are emitted *inside* the apply
   handler, after success.
6. **Idempotency and retries.** A unique `source_draft_id` on action items and
   `integration_operations.idempotency_key` for outbound Jira calls make approval retries safe. A
   failed integration leaves the draft in `failed` with the provider error, and the queue offers a
   retry that reuses the same ledger key.
7. **Connectors are honest.** Every integration reports `live` or `mock`, every cached row carries
   `source`, and the UI shows a development-mode banner. Jira and GitHub have real REST
   implementations; mock mode reads a local dataset so the workflow is demonstrable without
   credentials. Teams transcript retrieval is implemented against Microsoft Graph and is disabled
   with a clear message when credentials are absent; transcript upload is the supported path.
8. **RBAC in the backend.** Four roles are enforced in FastAPI dependencies and services. Team
   members see only their own action items and may only change status. Sponsors are read-only.
   Private meetings are filtered from listings and return 404 to non-managers, are refused by the
   analysis endpoint with 409, and never reach a model provider.
9. **Privacy and audit.** Passwords use PBKDF2-SHA256; JWTs are short-lived and configurable;
   request logs exclude bodies and transcript content; credentials are environment-only. Every
   mutation writes an append-only change-history row with actor, source and before/after JSON.

## What was built

- FastAPI backend with 19 relational models, 40+ endpoints, JWT auth, RBAC, migrations runner,
  demo seed, and six agents organised by responsibility.
- React + Tailwind frontend with 17 pages, role-aware navigation, a review queue with structured
  editing and evidence display, dashboards with Recharts, and explicit integration status.
- 56 pytest tests covering parsing, relative dates, evidence validation, extraction, dedupe,
  matching, RBAC, privacy, API contracts and the end-to-end path from upload through approved Jira
  write (including idempotent re-approval and post-approval notification).
- README, architecture, this write-up, demo script and a Docker compose stack (not executed here
  because Docker is unavailable in the environment).

## Trade-offs and what I would do next

- **Deterministic extraction over LLM extraction** buys traceability and reproducibility at the cost
  of recall on unusual phrasing. An LLM extractor could be added behind the same validation gate,
  where it can only propose items that pass evidence checks.
- **SQLite default** keeps setup to one command; the schema targets PostgreSQL and the compose
  stack uses it. Real deployments should run the versioned migration on Postgres.
- **Transcript upload vs Teams** — the demo uses upload because tenant permissions were unavailable.
  The Graph connector needs `OnlineMeetingTranscript.Read.All` and an organiser id to be exercised.
- **Notification delivery** is in-app only; email/Teams delivery would plug into the same
  post-approval function.
- **No semantic search**, so `pgvector` is intentionally absent.
