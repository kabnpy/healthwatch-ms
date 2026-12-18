#!/usr/bin/env bash
# Exercise real row locks without connecting to the agency database.
set -euo pipefail
cd "$(dirname "$0")/../backend"
runtime=podman
command -v podman >/dev/null || runtime=docker
export POSTGRES_PASSWORD
POSTGRES_PASSWORD="$(openssl rand -hex 24)"
container="$("$runtime" run --rm -d -p 127.0.0.1::5432 -e POSTGRES_PASSWORD docker.io/library/postgres:17)"
trap '"$runtime" stop -t 2 "$container" >/dev/null' EXIT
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

from app.core.db import engine
from app.models import RenewalCreate, RenewalStatus, RenewalTransition
from app.services.renewal import RenewalConflictError, RenewalService
from tests.test_renewal_service import _create_policy_fixture, test_renewal_evidence_is_scoped_and_revisions_are_preserved

with Session(engine) as session:
    test_renewal_evidence_is_scoped_and_revisions_are_preserved(session)
    policy, _ = _create_policy_fixture(session)
    renewal = RenewalService.create_renewal(session=session, renewal_in=RenewalCreate(
        policy_id=policy.id, renewal_period_start=date(2027,1,1), renewal_period_end=date(2027,3,31)))
    renewal_id = renewal.id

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
