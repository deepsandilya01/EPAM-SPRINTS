# Stage 1: Static Next.js export for unified single-container deployment
FROM node:20-alpine AS frontend-export
WORKDIR /app/frontend
ARG NEXT_PUBLIC_SUPABASE_URL=""
ARG NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=""
ENV NEXT_PUBLIC_SUPABASE_URL=${NEXT_PUBLIC_SUPABASE_URL} \
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=${NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY}
COPY frontend/package*.json ./
RUN npm ci --include=dev
COPY frontend/ ./
RUN NEXT_EXPORT=true NEXT_PUBLIC_API_BASE_URL="" npm run build

# Stage 2: Dedicated FastAPI backend runtime
FROM python:3.11-slim AS backend
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=production \
    PORT=5001

RUN addgroup --system --gid 10001 appuser && \
    adduser --system --uid 10001 --ingroup appuser appuser

COPY requirements.txt alembic.ini ./
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appuser alembic/ ./alembic/
COPY --chown=appuser:appuser backend/ ./backend/

USER appuser

EXPOSE 5001
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"5001\")}/health', timeout=3)" || exit 1
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-5001}"]

# Stage 3: Next.js production frontend server (used by Docker Compose)
FROM node:20-alpine AS frontend
WORKDIR /app/frontend

ARG NEXT_PUBLIC_API_BASE_URL=""
ARG BACKEND_INTERNAL_URL=""
ARG NEXT_PUBLIC_SUPABASE_URL=""
ARG NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=""
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL} \
    BACKEND_INTERNAL_URL=${BACKEND_INTERNAL_URL} \
    NEXT_PUBLIC_SUPABASE_URL=${NEXT_PUBLIC_SUPABASE_URL} \
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=${NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY} \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000

COPY frontend/package*.json ./
RUN npm ci --include=dev
COPY frontend/ ./
RUN npm run build && chown -R node:node /app/frontend

USER node

EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD node -e "fetch('http://127.0.0.1:' + (process.env.PORT || 3000) + '/').then((r) => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"
CMD ["npm", "run", "start"]

# Stage 4: Unified Render / single-container Web Service image (default build target)
FROM backend AS unified
ENV PORT=10000
COPY --from=frontend-export --chown=appuser:appuser /app/frontend/out ./frontend/out
EXPOSE 10000
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
