# HealthWatch MS - Development Guide

## Local Development Workflow (Podman & Docker)

All workspace commands live in root [package.json](package.json) and auto-detect **Podman** (`podman compose` / `podman-compose`) or **Docker** (`docker compose`).

```bash
# Start PostgreSQL + Mailpit in Podman/Docker, apply migrations, seed initial data,
# and run FastAPI + Vite natively with hot-reload:
bun run dev

# Check container runtime, DB, API, and frontend status:
bun run status

# Manage background backing services (PostgreSQL + Mailpit):
bun run up
bun run down
bun run logs
```

### Service URLs (Local Development)

| Service | URL | Notes |
| :--- | :--- | :--- |
| **Frontend** | <http://localhost:5173> | Vite Hot-Module-Replacement |
| **Backend API** | <http://localhost:8000> | FastAPI with auto-reload |
| **Swagger UI** | <http://localhost:8000/docs> | Interactive API documentation |
| **ReDoc** | <http://localhost:8000/redoc> | Alternative API documentation |
| **Mailpit** | <http://localhost:1080> | Local email inspection (SMTP on port 1025) |
| **Adminer** | <http://localhost:8080> | Optional DB UI (`bun run up adminer`) |

---

## Workspace Commands

```bash
bun run dev:backend       # Run FastAPI dev server natively
bun run dev:frontend      # Run Vite dev server natively
bun run test              # Run backend pytest + frontend vitest suites
bun run test:backend      # Run pytest on a fresh in-memory SQLite database
bash scripts/test-renewal-postgres.sh # Test migrations and conflicting writes in disposable PostgreSQL 17
bun run test:frontend     # Run frontend vitest suite
bun run test:e2e          # Run Playwright E2E suite
bun run typecheck         # Run frontend TypeScript compiler check
bun run typecheck:backend # Run backend mypy type check
bun run lint              # Run Ruff and Biome linters
bun run format            # Auto-format backend and frontend
bun run build             # Build frontend production bundle
bun run client            # Export OpenAPI schema and regenerate TypeScript client
bun run migrate           # Apply Alembic database migrations
bun run seed              # Seed realistic underwriting and client portfolio
bun run clean             # Remove Python caches and frontend build artifacts
```

---

## Renewal upgrade

Apply `bun run migrate` before using the evidence workflow. Migration `84ad575ef310` adds an empty decision history. It never infers review or payment from legacy statuses. For an open legacy case at client invitation or payment, reopen the terms, confirm the insurer evidence and record the receipt again before completing. This records verification and makes no ledger posting. Completed historical cases remain unchanged. Back up the database and document storage before upgrades.

The PostgreSQL check needs the backend virtual environment, OpenSSL and Podman or Docker. It uses a random localhost port and a fresh ephemeral database. Ordinary pytest never resets the configured application database.

## Container Files

- `Dockerfile`: Unified production build (Stage 1 builds the React SPA with Bun; Stage 2 runs FastAPI on Python 3.14 and serves the embedded SPA).
- `compose.yml` + `compose.override.yml`: Backing services (`db` PostgreSQL 17, `mailpit`, `adminer`) and the unified `backend` app container (built from root `Dockerfile`), compatible with both rootless Podman and Docker Compose.

---

## Pre-Commit & Code Quality (`prek`)

```bash
cd backend
uv run prek install -t pre-commit -t commit-msg
uv run prek run --all-files
```
