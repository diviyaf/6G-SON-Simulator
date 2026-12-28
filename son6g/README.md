# 6G self-organizing network, operated by AI agents

A prototype: a simulated 6G radio network, six self-organizing (SON) functions, and a guarded interface that AI agents use to run it.

- **Backend:** Python 3.11+, FastAPI, NumPy. REST, a live stream (server-sent events) and an MCP endpoint, all on one live network.
- **Front end:** React 19, TypeScript, Vite, Tailwind CSS 4, TanStack Query (AJAX requests and cache), Radix UI, Motion, Recharts.

## Run it

    cd backend
    python3 -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
    pip install -e ".[dev]"
    uvicorn son.api:app --port 8000

Open http://localhost:8000. The front end is already built, so Node is not needed. Run one server process only (no `--workers`), because the network lives in memory.

To work on the front end (Node 22.12 or later), leave the server running, then:

    cd frontend
    npm install
    npm run dev          # http://localhost:5173, passes /api to port 8000
    npm run build        # updates what the server serves

Checks: `pytest` and `python -m son.benchmark --seeds 20` in `backend`.

## Connect an agent

MCP over HTTP at `http://localhost:8000/mcp`. Send an `X-Agent-Name` header, so that leases can tell agents apart. Without MCP, post JSON to `/api/tools/<name>`. API reference: `/docs`.

To let Claude operate the network from the Agents page, set `ANTHROPIC_API_KEY` before starting the server. Calls are billed to that key.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `SON_OPERATOR_KEY` | `local` | Needed for approvals, goals and settings. **Change it before anyone but you can reach the server, and never give it to an agent.** |
| `SON_ALLOWED_HOSTS` | | Extra host names to answer to, separated by commas |
| `SON_SCENARIO` | `badconfig` | `steady`, `outage`, `crowd`, `night`, `newsite`, `badconfig` |
| `SON_MODE` | `guarded` | `advise` (all changes wait), `guarded` (high risk waits), `full` (only goal changes wait) |
| `SON_SEED` | `7` | A different number gives a different network |
| `SON_TICK_SECONDS` | `0.75` | Real seconds per 10 seconds of network time |
| `ANTHROPIC_API_KEY`, `SON_CLAUDE_MODEL` | none, `claude-opus-5-6` | Claude as operator |

## Where things are

    backend/son/
      radio.py             path loss, shadowing, antennas, interference
      network.py           cells, users, handovers, KPIs, goals, scenarios
      twin.py              forecasts with and without a change
      functions.py         issue detection and the six SON planners
      actions.py           what can change, limits, risk
      control.py           leases, approvals, verification, rollback, audit log
      tools.py             the ten agent tools, one definition for REST, MCP and Claude
      operators.py         built-in scripted agents
      runtime.py           live clock, untouched copy for comparison, broadcast
      api.py  mcp_endpoint.py  claude_operator.py
    frontend/src/
      api.ts               types, requests, live stream
      components/  views/

## Limits

- The radio is simplified and handover failures are statistical. No scheduler, beam tracking, sensing or core network.
- The twin shares the simulator's physics. Only its radio map and random draws differ, so its forecasts are better than a real twin's would be.
- The benchmark uses the built-in scripted agents, not a language model.
- State is in memory: a restart clears the network and the audit log.
- The operator key is one shared secret over plain HTTP. For more than a demo, put real sign-in and HTTPS in front. Agent tools and the live view need no key.
- Tool names and formats are this prototype's own, not a 3GPP or O-RAN interface.
- For real equipment, write adapters that replace `Network` for reading and `actions.apply` for changes, and keep `control.py` between agents and the network.
