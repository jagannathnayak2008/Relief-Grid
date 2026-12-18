<p align="left">
  <img src="frontend/public/brand/reliefgrid-logo.png" alt="ReliefGrid Logo" width="72" height="72" />
</p>

# ReliefGrid — Agentic AI Disaster-Response Decision Support

> **Tagline:** *"From disaster information to intelligent action."*  
> **Core Principle:** **"The engine calculates, AI explains, humans approve."**  
> **Notice:** All disaster scenarios, flood depths, populations, and inventories are **illustrative simulated data**. Simulated dispatch orders never transmit to real-world systems.

---

## Problem Statement
During fast-moving floods, emergency operations teams must triage impacted zones, forecast 48-hour needs, route around damaged corridors, and allocate limited relief stock without violating emergency reserves. Relying on a plain LLM chatbot risks hallucinated population numbers, stock over-allocation, or routing over washed-out roads—while static spreadsheets cannot critique their own plans, explain trade-offs, or replan rapidly when conditions shift.

## Solution
**ReliefGrid** pairs **deterministic Python decision-support engines** (`backend/app/engines/`) with a **Google ADK multi-agent system** (`backend/app/agents/`) and a **React + Vite command console** (`frontend/src/`):
- Every numerical calculation (demand, priority scores, routing, allocation, fairness, verification, diffs) runs in pure deterministic Python functions.
- **8 specialised ADK agents** orchestrate the workflow, query live **Open-Meteo** weather context, critique plans in a **max-2-round review loop**, and explain verified changes in plain language.
- High-risk actions (**Approve** and **Dispatch**) are gated on passing verification checks, a **SHA-256 `plan_hash`**, explicit human confirmation, and an **append-only risk-tagged audit log**.

---

## Multi-Agent Architecture

```mermaid
flowchart TD
    UI[React + Vite UI<br/>6 Screens + Landing] -->|POST /api/agent/run| API[FastAPI Backend<br/>app/main.py]
    API --> SEQ[Google ADK SequentialAgent<br/>reliefgrid_orchestrator]

    subgraph ADKPipeline [Ordered Multi-Agent Pipeline]
        SEQ --> OP[1. orchestrator_planner<br/>Writes step_plan]
        OP --> DI[2. disaster_intelligence_agent<br/>get_disaster_scenario + get_weather_context]
        DI --> DA[3. demand_agent<br/>calculate_resource_demand]
        DA --> PA[4. priority_agent<br/>calculate_zone_priorities]
        PA --> LA[5. logistics_agent<br/>find_available_routes]
        LA --> LOOP[6. LoopAgent max_iterations=2<br/>allocate_review_loop]
        LOOP --> OR[7. orchestrator_reporter<br/>Writes final_report]
    end

    subgraph ReviewLoop [Critique & Revision Loop max 2 rounds]
        LOOP --> AA[allocation_agent<br/>R1: priority_first / R2: balanced]
        AA --> RA[review_agent<br/>detect_scenario_changes + verify_relief_plan]
        RA -->|Failed & Round < 2| AA
        RA -->|Passed: approve_plan_and_exit_loop| LOOP
    end

    DI <-->|HTTPS 5s timeout + 1 retry| OM[Open-Meteo Forecast API<br/>No API key required]
    ADKPipeline <-->|google-genai| GEM[Gemini API<br/>Backend .env key only]
    ADKPipeline -->|Deterministic State| ENG[Python Engines<br/>scoring, demand, logistics, allocation, fairness, verification, comparison]
    API <-->|Persist & Read-Back| DB[(Supabase PostgreSQL<br/>or local runtime_store.json)]
```

---

## Agent & Tool Roster (`backend/app/agents/`)

| Agent Name | Role | ADK Tools Used | Output Key |
| :--- | :--- | :--- | :--- |
| `orchestrator_planner` | Converts plain-language goal into a numbered 6-step plan (treats goal as passive data) | — | `step_plan` |
| `disaster_intelligence_agent` | Loads simulated flood scenario (and applies optional What-If changes) + fetches live weather | `get_disaster_scenario`, `get_weather_context` | `intelligence_summary` |
| `demand_agent` | Calculates illustrative 48-hour water, food, and medical demand | `calculate_resource_demand` | `demand_summary` |
| `priority_agent` | Scores (0–100) and ranks zones with 40% severity / 30% population / 20% vulnerability / 10% access | `calculate_zone_priorities` | `priority_summary` |
| `logistics_agent` | Finds shortest open roads from active warehouses; marks unreachable zones `Inaccessible` | `find_available_routes` | `logistics_summary` |
| `allocation_agent` | Allocates active stock within reserve caps (`priority_first` in Round 1; `balanced` on revision) | `allocate_relief_resources` | `allocation_summary` |
| `review_agent` | Detects scenario changes when replanning; audits stock, roads, reserve, critical & fairness checks | `detect_scenario_changes`, `verify_relief_plan`, `approve_plan_and_exit_loop` | `review_summary` |
| `orchestrator_reporter` | Summarises verified session state into an illustrative decision-support report | — | `final_report` |

### Review Loop (Max 2 Rounds)
- `LoopAgent(max_iterations=2)` pairs `allocation_agent` and `review_agent`.
- On baseline `scn-kestrel-flood-01`, **Round 1 (`priority_first`)** leaves reachable Zone D at `0%` coverage (`fairness gap = 100%`), failing `reachable_zones_fairness_floor`. `review_agent` withholds `approve_plan_and_exit_loop`, so **Round 2 (`balanced`, 35% floor)** runs, raises Zone D to `>= 35%`, passes all 5 checks, and calls `approve_plan_and_exit_loop` (`escalate=True`).
- If review still fails after 2 rounds, run status becomes `needs_human_attention` and cannot be approved.

### Human Approval, Plan Hash & Simulated Dispatch Flow
1. **Approval (`POST /api/runs/{run_id}/approval`):** Accepts `approve`, `reject`, or `request_changes` with plain-text `approver_name` (1–100 chars) and `note` (<= 500 chars). Refuses `approve` (`400`) if `verification.passed` is false. Computes and stores the canonical **SHA-256 `plan_hash`**.
2. **Revocation (`POST /api/runs/{run_id}/revoke-approval`):** Allowed prior to simulated dispatch (`400` after dispatch).
3. **Simulated Dispatch (`POST /api/runs/{run_id}/dispatch`):** Executes only if latest decision is `approve`, `verification.passed` is true, `plan_hash` still matches (`409` on mismatch), and the run was not already dispatched (`409` on double dispatch). Produces `status: "simulated"` dispatch orders only.
4. **Append-Only Audit Log (`GET /api/audit`, `GET /api/runs/{run_id}/audit`):** Records `plan_generated` (`low`), `review_round_passed` (`low`), `export` (`low`), `replan_requested` (`medium`), `review_round_failed` (`medium`), `error` (`medium`), `approval_granted` / `approval_rejected` / `changes_requested` / `approval_revoked` / `dispatch_simulated` (`high`).

---

## Safety & Security Guarantees
- **Engine Calculates, AI Explains, Humans Approve:** Numbers come solely from `backend/app/engines/`; grounded What-If explanations receive only calculated `facts[]` and fall back to `facts` if Gemini fails.
- **Simulated Data Only:** Every scenario, response, UI screen, and Markdown report carries simulated-data notices; dispatch orders carry `status: "simulated"`.
- **Prompt-Injection Defence:** User `goal` strings are wrapped in `<user_goal_data>` passive tags; ADK tools accept typed primitives / session state only.
- **Backend-Only Secrets:** `GEMINI_API_KEY` (mapped to `GOOGLE_API_KEY` in `backend/app/config.py`) and `SUPABASE_SERVICE_ROLE_KEY` live exclusively in backend environment variables. Frontend reads only `VITE_API_URL` and `VITE_USE_MOCK`.

---

## Tech Stack
- **Frontend:** React `18.3.1`, Vite `5.4.11`, React Router `6.28.0`, Leaflet `1.9.4` / React-Leaflet `4.2.1`, Recharts `2.13.3`, Lucide React `0.454.0`
- **Backend:** Python `3.11`, FastAPI, Pydantic / `pydantic-settings`, Uvicorn, `google-adk>=1.0.0,<2.0.0`, `httpx`, `supabase`, `pytest`
- **Database & External APIs:** Supabase PostgreSQL (`001_initial_schema.sql`, `002_stage5_approval_audit.sql`) with local JSON fallback (`runtime_store.json`), Open-Meteo Forecast API, Gemini API

---

## Local Setup

### 1. Backend (`backend`)
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
Edit `backend/.env` with your keys (see table below), then start the server:
```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
API docs: `http://127.0.0.1:8000/docs`

### 2. Frontend (`frontend`)
```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

### Environment Variables (Placeholders Only)

**Backend (`backend/.env`):**
| Variable | Placeholder | Required |
| :--- | :--- | :--- |
| `PORT` | `8000` | No (Render injects `$PORT`) |
| `ENVIRONMENT` | `development` or `production` | Yes |
| `GEMINI_API_KEY` | `your_gemini_api_key_here` | For live ADK/Gemini (falls back to `degraded=true` if absent) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Yes |
| `SUPABASE_URL` | `your_supabase_project_url` | Optional (uses local JSON if omitted) |
| `SUPABASE_SERVICE_ROLE_KEY` | `your_supabase_service_role_key` | Optional |
| `FRONTEND_URL` | `http://localhost:5173` | Yes (exact origin, no trailing slash) |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:5174,http://localhost:5175` | Optional |

**Frontend (`frontend/.env`):**
| Variable | Placeholder | Required |
| :--- | :--- | :--- |
| `VITE_API_URL` | `http://localhost:8000` | Yes |
| `VITE_USE_MOCK` | `false` | Yes |

---

## Running Tests & Build
- **Backend tests (`backend`):**
  ```powershell
  .venv\Scripts\python.exe -m pytest -v
  ```
- **Frontend production build (`frontend`):**
  ```powershell
  npm run build
  ```

---

## API Endpoints
- `GET /api/health` — backend, Supabase, and Gemini readiness
- `GET /api/scenario` — simulated flood scenario (`?scenario_id=...`)
- `POST /api/plan` — pure deterministic decision-engine plan
- `POST /api/whatif` — deterministic What-If disruption simulation & diff
- `POST /api/agent/run` — Google ADK multi-agent run or `baseline_run_id` replan
- `GET /api/agent/runs` — latest 20 persisted agent runs
- `GET /api/agent/runs/{run_id}` — full run details, trace & approval state
- `POST /api/runs/{run_id}/approval` — record `approve`, `reject`, or `request_changes`
- `POST /api/runs/{run_id}/revoke-approval` — revoke active approval before dispatch
- `POST /api/runs/{run_id}/dispatch` — create simulated dispatch orders
- `POST /api/runs/{run_id}/audit-export` — log Markdown report export (`low` risk)
- `GET /api/approvals` — recorded approval decisions
- `GET /api/audit` & `GET /api/runs/{run_id}/audit` — append-only audit events

---

## Deployment & Submission Links
See [DEPLOY.md](DEPLOY.md) for full Render, Vercel, and Supabase setup steps.
- **Public GitHub Repository:** https://github.com/jagannathnayak2008/Relief-Grid
- **Deployed Frontend (Vercel):** `<ADD_VERCEL_URL>`
- **Deployed Backend (Render):** `<ADD_RENDER_URL>`
- **3–5 Minute Demo Video:** `<ADD_DEMO_VIDEO_URL>`

---

## Known Limitations
- **Simulated Data Only:** Scenarios, populations, depots, and convoy dispatches are illustrative simulations, not real telemetry.
- **Gemini Free-Tier Rate Limits:** The 8-agent sequential ADK pipeline executes multiple LLM calls per run; on free-tier API keys with tight RPM quotas, rapid consecutive runs may hit `429` (`_ResourceExhaustedError`) and trigger the verified `degraded: true` deterministic fallback.
- **Render Free-Tier Cold Starts:** Initial requests after inactivity can take 30–50 seconds; the frontend uses a 155s agent-run timeout (`45s` standard timeout) with a waking-up status message.
