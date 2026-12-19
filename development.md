# HealthWatch MS - Development Guide

## Local Development Workflow (Podman & Docker)

All workspace commands live in root [package.json](package.json) and auto-detect **Podman** (`podman compose` / `podman-compose`) or **Docker** (`docker compose`).

```bash
# Start PostgreSQL + Mailpit in Podman/Docker, apply migrations, create the admin account,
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
bun run test:e2e          # Run preflight check, then Playwright E2E suite (use CI for browser runs)
bun run test:e2e:preflight # Verify Playwright API, login, Mailpit, and seeded policy prerequisites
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

## Clean installation and release checks

Use a fresh PostgreSQL database for synthetic work. Set the database credentials, secret key and initial administrator credentials before the first start. Leave `SEED_DEMO_DATA=false` for an empty portfolio. `bun run dev` creates the schema with Alembic and initializes the administrator. On an isolated demonstration installation, use `bun run seed` or start once with `SEED_DEMO_DATA=true`. Turn the flag off again before restarting.

An empty portfolio needs no historical backfill. `bun run migrate` applies pending schema changes to an existing installation. Keep `AUTO_CREATE_TABLES=false` for managed installations. Creating missing tables from metadata cannot upgrade existing columns. Use a fresh database for a clean rehearsal and retain the original database until verification is complete.

`bash scripts/test-renewal-postgres.sh` needs the backend virtual environment, OpenSSL and Podman or Docker. It uses a random localhost port and an ephemeral PostgreSQL 17 database. It checks that two starts create one renewal and two simultaneous edits produce one conflict. Ordinary pytest uses SQLite.

### Confirmed earnings

As administrator, set `product_details.commission_arrangements` on the carrier's product. Preserve earlier entries and add changes with distinct effective dates. For example, this synthetic arrangement applies to terms starting on or after 1 January 2026.

```json
{"commission_arrangements":[{"effective_from":"2026-01-01","rate_percent":"10.00","calculation_base":"net_premium","earning_condition":"on_insurer_confirmation"}]}
```

Allowed bases are `net_premium` and `total_premium`. The other conditions are `on_cover` and `on_settlement`. Without a configured schedule the product's default commission rate applies to net premium on full settlement. A missing net premium requires review.

For written confirmation, create an expected entitlement through the finance API with zero earned and no earning date. Open the entitlement in Commissions, select **Record insurer confirmation**, enter the insurer reference and confirmation date, and upload its letter. Confirm the amount moves into earned commission in T5 on that date. A commission receipt is a separate transaction.

For renewal, upload the insurer receipt and schedule in either order. Finance selects the matching client, carrier, policy, renewal and receipt in Direct Settlements. Record the full agreed amount against the uploaded receipt. On completion the system creates a successor term and allocates the previously unmatched payment to its renewal obligation. Agency cash stays unchanged.

### Database and document recovery

Use PostgreSQL 17 client tools, the matching application revision and the backend virtual environment. Stop application writes and document workers for the whole snapshot. Keep backups encrypted and limit access to authorized operators. Set `SOURCE_URL` and `RESTORE_URL` to PostgreSQL connection URLs accepted by libpq, targeting separate databases. The restore target must be newly created and empty. Use absolute paths for the document root and the new backup and restore directories. Keep these directories separate from one another.

```bash
cd backend
set -eu
umask 077
mkdir "${BACKUP:?}" "${RESTORED_STORE:?}"
DATABASE_URL="${SOURCE_URL:?}" STORAGE_BASE_DIR="${SOURCE_STORE:?}" \
  .venv/bin/python scripts/recovery_manifest.py > "$BACKUP/before.json"
pg_dump --format=custom --file="$BACKUP/database.dump" "$SOURCE_URL"
tar -C "$SOURCE_STORE" -cf "$BACKUP/documents.tar" .
pg_restore --exit-on-error --no-owner --dbname="${RESTORE_URL:?}" "$BACKUP/database.dump"
tar -C "$RESTORED_STORE" -xf "$BACKUP/documents.tar"
DATABASE_URL="$RESTORE_URL" STORAGE_BASE_DIR="$RESTORED_STORE" \
  .venv/bin/python scripts/recovery_manifest.py > "$BACKUP/after.json"
cmp "$BACKUP/before.json" "$BACKUP/after.json"
```

The manifest checks row counts and hashes across public tables and SHA-256 hashes for files. A missing document fails verification. It does not verify PostgreSQL server roles, grants, secrets or external configuration. Verify these separately. Start the restored application in isolation, sign in with each role, check sensitive access denials, compare T1–T8 totals and exports, and download previously issued documents. Record results in the [release checks](docs/release_checks.md) before switching traffic.

## Container Files

- `Dockerfile`: Unified production build (Stage 1 builds the React SPA with Bun; Stage 2 runs FastAPI on Python 3.14 and serves the embedded SPA).
- `compose.yml` + `compose.override.yml`: Backing services (`db` PostgreSQL 17, `mailpit`, `adminer`) and the unified `backend` app container (built from root `Dockerfile`), compatible with both rootless Podman and Docker Compose.

---

## Playwright Browser Verification (CI)

Use `bun run test:frontend` (Vitest) for local frontend feedback and run Playwright in CI rather than locally.

- **Focused browser feedback (`smoke`):** Open **Actions → Playwright Tests → Run workflow**, select the intended branch, choose `smoke`, and keep `debug_enabled` set to `false`. Verify the resulting commit SHA. `smoke` runs navigation, policy detail, and renewal sheet specs in a single shard.
- **Full suite:** Pull requests touching relevant paths (including root `bun.lock` and `package.json`) automatically run the full 4-shard suite. Use manual `workflow_dispatch` with `suite=full` to check repeatability or run against changes outside the path filter.
- **Inspecting results:** Check the actual shard steps, separate browser and auth-setup totals, report completeness status, and merged HTML report artifact. A green aggregate can reflect legitimately skipped jobs on non-manual docs-only runs.
- **Triaging failures:** Inspect the first failing step in a shard before investigating report merging. Use synthetic data and disposable CI services only; keep traces, storage state, and raw logs private.
- **Seeded fixtures & preflight:** CI runs `frontend/scripts/playwright-preflight.mjs` before each shard to confirm API readiness, disposable admin login, Mailpit readiness, and the required seeded fixtures (`010/070/1/012473/2017` and `JUB/POL/MOT/2024/09124`) using bounded pagination over `/api/v1/policies/`. `bun run test:e2e` runs the same preflight first and stops on failure.

## Pre-Commit & Code Quality (`prek`)

```bash
cd backend
uv run prek install -t pre-commit -t commit-msg
uv run prek run --all-files
```
