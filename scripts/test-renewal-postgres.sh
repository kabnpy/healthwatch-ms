#!/usr/bin/env bash
# Exercise real row locks without connecting to the agency database.
set -euo pipefail
cd "$(dirname "$0")/../backend"
runtime=podman
command -v podman >/dev/null || runtime=docker
export STORAGE_BASE_DIR
STORAGE_BASE_DIR="$(mktemp -d)"
export POSTGRES_PASSWORD
POSTGRES_PASSWORD="$(openssl rand -hex 24)"
container="$("$runtime" run --rm -d -p 127.0.0.1::5432 -e POSTGRES_PASSWORD docker.io/library/postgres:17)"
trap '"$runtime" stop -t 2 "$container" >/dev/null; rm -r -- "$STORAGE_BASE_DIR"' EXIT
port="$("$runtime" port "$container" 5432/tcp | head -1)"
[[ "$port" =~ ^127\.0\.0\.1:[0-9]+$ ]]
export DATABASE_URL="postgresql+psycopg://postgres:${POSTGRES_PASSWORD}@${port}/postgres"
for attempt in {1..30}; do
    if "$runtime" exec "$container" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
    sleep 1
done
.venv/bin/alembic upgrade head
.venv/bin/python - <<'PY'
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

from sqlmodel import Session

from app.core.db import engine, init_db
from app.models import RenewalCreate, RenewalStatus, RenewalTransition
from app.services.renewal import RenewalConflictError, RenewalService, RenewalValidationError
from tests.test_renewal_service import _create_policy_fixture, test_renewal_evidence_is_scoped_and_revisions_are_preserved

with Session(engine) as session:
    init_db(session)
    test_renewal_evidence_is_scoped_and_revisions_are_preserved(session)
    policy, _ = _create_policy_fixture(session)
    policy_id = policy.id

start_barrier = Barrier(2, timeout=10)
def start(_):
    with Session(engine) as session:
        start_barrier.wait()
        try:
            return RenewalService.create_renewal(session=session, renewal_in=RenewalCreate(
                policy_id=policy_id, renewal_period_start=date(2027,1,1), renewal_period_end=date(2027,3,31))).id
        except RenewalValidationError as exc:
            assert "active renewal" in str(exc)
            return None

with ThreadPoolExecutor(max_workers=2) as pool:
    created = [result for result in pool.map(start, range(2)) if result]
    assert len(created) == 1
    renewal_id = created[0]

barrier = Barrier(2, timeout=10)
def edit(target):
    with Session(engine) as session:
        case = RenewalService.get_renewal(session=session, renewal_id=renewal_id)
        action = RenewalTransition(expected_version=case.version, target_status=target)
        barrier.wait()
        try:
            RenewalService.transition_renewal(session=session, renewal_id=renewal_id, transition_in=action)
        except RenewalConflictError:
            return "conflict"
        return "saved"

with ThreadPoolExecutor(max_workers=2) as pool:
    assert sorted(pool.map(edit, [RenewalStatus.CARRIER_RECEIVED, RenewalStatus.CANCELLED])) == ["conflict", "saved"]
with Session(engine) as session:
    assert len(RenewalService.get_decisions(session=session, renewal_id=renewal_id)) == 1
print("PostgreSQL migration, evidence history and competing writers passed.")
PY
