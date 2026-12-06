# ACR-Win — Autonomous Container Remediation Framework (Prototype)

MVP implementation of the Hub-and-Spoke architecture from the project proposal:
monitors Docker containers, diagnoses failures (Tier 1 regex rules, Tier 2 Gemini AI),
validates any remediation against a command whitelist, and executes safe fixes automatically.

## Architecture

```
 [Agent]  --heartbeat/telemetry-->  [Hub / FastAPI]  --serves-->  [Dashboard]
   |  watches Docker Engine API         |  Tier 1: regex rules
   |  executes whitelisted commands     |  Tier 2: Gemini (if unmatched)
   |  reports outcome                   |  Whitelist validation gate
                                         |  SQLite: agents/incidents log
```

- **Agent is a pull-based poller** (no inbound ports needed on the monitored host):
  it registers, sends heartbeats, POSTs telemetry when it sees a bad container, then
  polls `/agents/{id}/commands` for anything the Hub has authorized, executes it via
  the local whitelist executor, and reports the result back.
- **The Hub never lets the AI execute anything directly.** Gemini is only allowed to
  pick one of a fixed set of named actions (`restart_container`, `start_dependencies`,
  `cleanup_disk`, `clear_cache`) — it cannot return arbitrary shell text. If it picks something outside
  that set, or its own confidence is low, the incident is marked `pending_approval` and
  shows up in the dashboard for a human to approve/reject.

## Requirements

- Docker Desktop running (Windows, WSL2 backend) — the Agent talks to it via the
  Docker Engine API (`docker` Python SDK), same as Docker Desktop itself.
- Python 3.11+ (tested against 3.14).
- Optional: a free Google AI Studio API key for Tier 2 diagnosis. Without one, the
  system still works — it just skips straight to `pending_approval` for anything
  Tier 1 doesn't recognize.

## Running it

Two processes, both on the same machine for this prototype (Hub could run remotely
later — the Agent only needs `HUB_URL` changed).

```powershell
# Terminal 1 - Hub
cd hub
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\uvicorn app.main:app --reload --port 8000

# Terminal 2 - Agent
cd agent
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m agent.main
```

Dashboard: http://localhost:8000/  (served directly by the Hub, no build step)

## Demo script (for the Wednesday check-in)

1. `docker run -d --name demo-nginx nginx` — a healthy container the agent picks up
   on its next poll (shows "Healthy" on the dashboard).
2. `docker exec demo-nginx sh -c "kill 1"` — kills the container's main process,
   Docker marks it `Exited`.
3. Within one poll interval (default 15s) the dashboard shows a new incident:
   Tier 1 matched on container-exit, action `restart_container` was whitelisted and
   auto-executed, and the container flips back to `Healthy`.
4. To show Tier 2 + manual approval: run a container that logs something Tier 1's
   rules don't recognize (see `agent/config.py` for the rule list) — it'll route to
   Gemini (or straight to `pending_approval` with no API key), and you approve it
   from the dashboard.

## What's simplified vs. the full proposal (and why)

| Proposal | Prototype | Why |
|---|---|---|
| React.ts dashboard | Static HTML/JS served by FastAPI | No Node/npm on this machine; API contract is identical so swapping in React later doesn't touch the Hub |
| PostgreSQL | SQLite | Zero extra install; same SQLAlchemy models, swapping the connection string is a one-line change |
| JWT auth | Static per-agent API key | Faster to stand up; JWT is a drop-in upgrade to `hub/app/security/auth.py` |
| Windows service files / metrics | psutil (CPU/RAM) | Already in scope, included |

Everything else (Hub-and-Spoke split, Tier 1/Tier 2 diagnosis, whitelist gate,
Docker SDK remediation, incident logging) is implemented as specified.
