# RE:Flow Frontend — Sprint 2 (Next.js + TypeScript + D3.js)

Independent Next.js App Router frontend for **RE:Flow — Temporal Disruption Simulation & Intervention Window Engine** (Team PHOTON Sprint 2, Feature 10).

## Technology Stack

- **Framework**: Next.js 15 (App Router) + React 19 + TypeScript (`strict: true`)
- **Styling**: Tailwind CSS (strict black-and-white enterprise palette with restrained status accents)
- **State Management**: Redux Toolkit + React Redux
- **Visualization**: D3.js v7 (TypeScript-based responsive SVG charts)
- **API Client**: Centralized Axios instance + feature-scoped API services
- **Forms & Validation**: React Hook Form + Zod
- **Icons**: Lucide React

## Feature-Based Folder Structure

```text
frontend/src/
├── AppRoutes.tsx                 # Central route-to-feature mapping (/, /dashboard, /simulation, /overview, /settings)
├── store.ts                      # Redux store & typed hooks
├── app/                          # Clean Next.js App Router shell (layout, globals, providers, page.tsx)
├── features/
│   ├── dashboard/                # Dashboard & Supply Chain Overview feature
│   │   ├── components/           # SupplyChainGraph (read-only 4-tier DAG)
│   │   ├── hooks/                # useBackendSync
│   │   ├── pages/                # DashboardPage, OverviewPage
│   │   ├── services/             # dashboardApi (/api/health, /api/graph, /api/downstream)
│   │   └── slices/               # dashboardSlice
│   ├── simulation/               # Sprint 2 Disruption Simulation & Intervention feature
│   │   ├── components/           # DisruptionForm, InventoryDepletionChart, TimelineScrubber, InterventionGauge, AffectedOrdersTable
│   │   ├── pages/                # SimulationPage
│   │   ├── services/             # simulationApi (/api/v1/simulation/disrupt)
│   │   ├── slices/               # simulationSlice, simulationSelectors
│   │   └── simulationSchema.ts   # Zod validation schema
│   ├── settings/
│   │   └── pages/                # SettingsPage
│   └── shared/                   # Shared layout shell, UI primitives, Axios client, types, utils
│       ├── components/           # AppShell, Sidebar, TopNav, Card, Badge, EmptyState, ErrorBoundary
│       ├── services/             # axiosInstance
│       ├── types/                # graph.ts, simulation.ts
│       └── utils/                # constants.ts, format.ts
└── store.ts                      # Redux store & typed hooks
```

## Environment Variables

Copy `.env.local.example` to `.env.local`:

```bash
NEXT_PUBLIC_API_BASE_URL=http://localhost:5001
```

## Running Both Applications Independently

### 1. Start the Python FastAPI Backend

From the repository root:

```bash
python3 backend/app/main.py
```

### 2. Start the Next.js Frontend

From `frontend/`:

```bash
npm install
npm run dev
```

Open `http://localhost:3000`.

## Render Cloud Deployment (Unified Docker Service)

The repository root [Dockerfile](../Dockerfile) and [render.yaml](../render.yaml) deploy both the Next.js UI and the FastAPI backend on **one single Render Docker Web Service**:
1. Stage 1 (`node:20-alpine`) builds the static Next.js bundle (`NEXT_EXPORT=true NEXT_PUBLIC_API_BASE_URL="" npm run build` → `frontend/out/`).
2. Stage 2 (`python:3.11-slim`) runs `uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000}` and serves the Next.js UI at `/`, `/dashboard`, `/simulation`, `/overview`, `/settings` alongside FastAPI at `/api/*` and `/docs` on the same URL.

