# FINAL DEPLOYMENT GUIDE — PHOTON / RE:Flow

**Supported Topologies:**
1. **Unified Single Container (`Dockerfile` target `unified` / `render.yaml`)** — FastAPI serves API + static exported Next.js frontend on port `10000`.
2. **Multi-Container Stack (`docker-compose.yml`)** — `backend` (`5001`), `frontend` (`3000`, internal `rewrites()` to `http://backend:5001`), optional `--profile local-db` (`postgres:16-alpine` + `migrate` job).
3. **CI/CD Automation (`.github/workflows/cd.yml`)** — Pre-release gates -> GHCR image push -> Alembic release migration -> Render webhook and/or VPS SSH Compose rollout -> `/api/v1/health/ready` smoke probe.

---

## 0. Local Development Setup

```bash
# Backend (Python 3.11+ recommended; local .venv uses 3.9.6)
cp .env.example .env
pip install -r requirements.txt
pip install -e ".[dev]"
uvicorn backend.app.main:app --host 127.0.0.1 --port 5001 --reload

# Frontend (Node.js 20+)
cd frontend
cp .env.local.example .env.local
npm ci
npm run dev
```

---

## 1. Required Production Environment Variables

See `.env.example` for safe template defaults:
- `ENVIRONMENT=production`
- `LOG_LEVEL=INFO`
- `COOKIE_SECURE=true` (when served behind HTTPS)
- `CORS_ORIGINS=https://your-frontend-domain` (or `FRONTEND_HOST`)
- `ALLOWED_HOSTS=api.your-domain.com,your-app.onrender.com`
- `DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require`
- Optional pooling: `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT`, `DB_POOL_RECYCLE`, `DB_CONNECT_TIMEOUT`
- Frontend separate-container runtime only: `BACKEND_INTERNAL_URL=http://backend:5001`, `NEXT_PUBLIC_API_BASE_URL=` (empty for same-origin proxy)

---

## 2. Database Migration & Seeding Procedure

Run migrations before starting/rolling traffic to new application containers:

```bash
# Local or Managed PostgreSQL (DATABASE_URL set)
alembic upgrade head

# Explicit Supabase target (downgrade protected)
alembic -x target=supabase upgrade head

# Optional first-time baseline seed (idempotent)
python -c "from backend.app.database.seeds.scenario_seeder import run_scenario_seed; print(run_scenario_seed().to_dict()['totals'])"
```

---

## 3. Docker & Render Deployment Commands

### Unified Container Build & Run
```bash
docker build --target unified -t reflow-unified:latest .
docker run -d -p 10000:10000 \
  -e ENVIRONMENT=production \
  -e DATABASE_URL="$DATABASE_URL" \
  -e COOKIE_SECURE=true \
  reflow-unified:latest
```

### Docker Compose (Separate Frontend + Backend + Local PostgreSQL)
```bash
docker compose --profile local-db up -d --build
docker compose logs -f backend frontend
```

### Render Blueprint (`render.yaml`)
1. Connect GitHub repository `deepsandilya01/EPAM-SPRINTS` (`main` branch).
2. Configure `DATABASE_URL` and `ALLOWED_HOSTS` in Render dashboard (`sync: false`).
3. Health probe uses `GET /health`.

---

## 4. Verification & Rollback Strategy

- **Post-Deploy Verification:**
  - `GET /health` -> HTTP `200` (`status: "healthy"`)
  - `GET /api/v1/health/ready` -> HTTP `200` (`database_connected: true`, expected `node_count`/`edge_count`)
  - `GET /api/v1/graph` -> HTTP `200`
- **Application Rollback:**
  - Re-deploy previous immutable GHCR tag `ghcr.io/<owner>/reflow-unified:<prev_sha>` or revert Render deploy to previous build.
- **Database Rollback:**
  - Take a pre-migration snapshot/backup before running `alembic upgrade head` in production. Note: automated `alembic downgrade` against `target=supabase` is intentionally disabled in `alembic/env.py` for data safety; schema reversions require restoring snapshot or explicit local/staging verification first.
