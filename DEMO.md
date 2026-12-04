# One-minute end-to-end demo

The fastest path is with the seeded demo data. The backend seeds on first start.

## Preconditions

```bash
# terminal 1
cd backend && ../.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# terminal 2
cd frontend && npm run dev
```

Open <http://127.0.0.1:5173>. If you have already used the workspace and want a clean story, stop the
API, delete `backend/pm_agent.db`, and start it again.

## The 60-second path

| Time | Action | What to point out |
|---|---|---|
| 0:00 | Sign in as **Project Manager** (`pm@demo.io` / `demo1234`) | Dashboard: portfolio KPIs, project progress, pending approvals, mock-integration warning |
| 0:08 | **Meetings → Weekly delivery sync → Analyse** | Transcript was parsed into timestamped, speaker-labelled lines |
| 0:18 | The analysis page opens | Six agents ran through LangGraph; counts per draft type; confidence meters; each card shows the supporting transcript quote |
| 0:30 | **Review queue → Action item "Prepare the rollback plan"** | Due date resolved from "end of week" to a real date; evidence quote; owner is a confirmed project member |
| 0:38 | Edit the due date or title, **Save changes**, then **Approve & apply** | Status becomes `edited` then `approved`; the change is applied once |
| 0:46 | Open **Jira** | A new `ATLAS-…` issue exists (mock mode is labelled); the issue list shows linked action items and activity signals |
| 0:52 | Open **Change history** and **Alerts → Notifications** | Approver, timestamp, before/after are recorded; the owner was notified only after approval |
| 0:58 | Reject another draft (e.g. a duplicate risk) | Nothing is created; rejection is logged |

## What the demo proves

- A transcript becomes evidence-linked drafts, not free text.
- Relative dates are converted; missing owners/dates stay empty and flagged.
- No Jira write and no notification happens before approval.
- Re-approving is idempotent (no duplicate Jira issue or action item).
- The audit trail names the approver and preserves before/after values.

## Extended 3-minute path

1. **Meetings → Lock icon** on a meeting: mark it private. Open it as `dev@demo.io` → 404. As PM, press
   **Analyse** → `409`: private meetings are never processed.
2. As `dev@demo.io`, open **Action items**: only Priya's items, status-only editing, no approval queue.
3. As `sponsor@demo.io`: read-only projects and dashboard, no review queue, no mutation controls.
4. As `admin@demo.io`: **Settings → Test connection** for Jira/GitHub/Teams returns mock-mode messages
   without pretending to be live; **Team** allows creating users and changing roles.
5. **Scope changes → Approve/Reject**: the transcript quotation and the "impact unknown" state remain
   visible.

## API-only dry run (no browser)

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"pm@demo.io","password":"demo1234"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -s http://127.0.0.1:8000/api/meetings -H "Authorization: Bearer $TOKEN"
curl -s -X POST http://127.0.0.1:8000/api/meetings/1/analyze \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{}'
curl -s "http://127.0.0.1:8000/api/drafts?status=pending" -H "Authorization: Bearer $TOKEN"
# approve a draft id from the previous response
curl -s -X POST http://127.0.0.1:8000/api/drafts/1/approve \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"note":"Reviewed"}'
```

## Recording

A recording is environment-dependent. Use the standard path above with any screen recorder; the app
itself already runs at demo speed. The backend logs each API call with a request id, which is useful
when narrating what the agents did.
