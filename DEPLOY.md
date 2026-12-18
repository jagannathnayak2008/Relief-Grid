# ReliefGrid Deployment Guide (Render + Vercel + Supabase)

## 1. Supabase Database Setup (Optional but Recommended)
1. Create a Supabase project and open **SQL Editor**.
2. Run the migrations in exact order:
   - `supabase/migrations/001_initial_schema.sql`
   - `supabase/migrations/002_stage5_approval_audit.sql`
3. Note: If Supabase credentials are omitted, ReliefGrid automatically falls back to local JSON storage (`backend/app/data/runtime_store.json`) and simulated JSON scenario files.

---

## 2. Backend Deployment on Render (Web Service)
- **Repository Root / Root Directory:** `reliefgrid/backend` *(or `backend` if repo root is `reliefgrid/`)*
- **Environment:** Python 3
- **Build Command:**
  ```bash
  pip install -r requirements.txt
  ```
- **Start Command:**
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT
  ```
- **Health Check Path:** `/api/health`

### Render Environment Variables
| Variable | Value / Placeholder | Notes |
| :--- | :--- | :--- |
| `PYTHON_VERSION` | `3.11.5` | Matches verified local runtime |
| `ENVIRONMENT` | `production` | Disables dev wildcard localhost regex |
| `GEMINI_API_KEY` | `your_gemini_api_key_here` | Mapped to `GOOGLE_API_KEY` at startup by `app/config.py` |
| `GEMINI_MODEL` | `gemini-3-flash-preview` | Active Gemini Flash model |
| `SUPABASE_URL` | `https://your-project.supabase.co` | Optional; enables Postgres persistence |
| `SUPABASE_SERVICE_ROLE_KEY` | `your_supabase_service_role_key` | Backend-only secret; never expose in frontend |
| `FRONTEND_URL` | `https://your-vercel-app.vercel.app` | Exact origin, **no trailing slash** |
| `CORS_ORIGINS` | `https://your-vercel-app.vercel.app` | Comma-separated allowed origins (optional if `FRONTEND_URL` is set) |

---

## 3. Frontend Deployment on Vercel
- **Root Directory:** `reliefgrid` *(or `.` if repo root is `reliefgrid/`)*
- **Framework Preset:** `Vite`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`
- **SPA Routing:** Included in `vercel.json` (`/(.*) -> /index.html`) so React Router deep links and page refreshes never 404.

### Vercel Environment Variables
| Variable | Value / Placeholder | Notes |
| :--- | :--- | :--- |
| `VITE_API_URL` | `https://your-render-service.onrender.com` | Exact Render backend URL, no trailing slash |
| `VITE_USE_MOCK` | `false` | Keeps app connected to the live FastAPI backend |

---

## 4. Cold-Start & Public Repo Checklist
- Render free-tier instances can sleep after inactivity; the frontend uses a **155-second** timeout for `POST /api/agent/run` (`45s` for standard endpoints) and shows `"Server is waking up, this can take up to 2 minutes"` while waiting.
- Never commit `.env`, `backend/.env`, `backend/.venv`, `node_modules`, `dist`, or `backend/app/data/runtime_store.json`.
