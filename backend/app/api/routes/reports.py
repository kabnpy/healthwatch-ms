"""Standard reports T1–T8 with JSON and permission-aware CSV export."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from app.api.deps import CurrentUser, SessionDep
from app.services.policy_term import PolicyTermService, T2PolicyRegisterResponse

router = APIRouter()


@router.get("/t2-policy-register", response_model=T2PolicyRegisterResponse)
def read_t2_policy_register(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    as_of: date | None = None,
    insurer_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Any:
    """T2 Policy Register: clients, carriers, policy numbers, subjects, sums, dates, status, and paid amounts."""
    return PolicyTermService.generate_t2_policy_register(
        session=session,
        as_of=as_of,
        insurer_id=insurer_id,
        product_id=product_id,
        status=status,
    )


@router.get("/t2-policy-register.csv", response_class=PlainTextResponse)
def export_t2_policy_register_csv(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    as_of: date | None = None,
    insurer_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Any:
    """Export T2 Policy Register as CSV."""
    report = PolicyTermService.generate_t2_policy_register(
        session=session,
        as_of=as_of,
        insurer_id=insurer_id,
        product_id=product_id,
        status=status,
    )
    return PlainTextResponse(
        content=PolicyTermService.t2_to_csv(report),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=t2-policy-register.csv"},
    )
