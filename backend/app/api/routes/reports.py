"""Standard reports T1–T8 with JSON and permission-aware CSV export."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from app.api.deps import CurrentUser, SessionDep
from app.services.policy_term import PolicyTermService, T2PolicyRegisterResponse
from app.services.work_queue import T6RenewalPerformanceResponse, WorkQueueService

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


@router.get("/t6-renewal-performance", response_model=T6RenewalPerformanceResponse)
def read_t6_renewal_performance(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    period_start: date | None = None,
    period_end: date | None = None,
    insurer_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
) -> Any:
    """T6 Renewal Performance: eligible expiries, in-progress, renewed, and lost cases."""
    return WorkQueueService.generate_t6_renewal_performance(
        session=session,
        period_start=period_start,
        period_end=period_end,
        insurer_id=insurer_id,
        product_id=product_id,
    )


@router.get("/t6-renewal-performance.csv", response_class=PlainTextResponse)
def export_t6_renewal_performance_csv(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    period_start: date | None = None,
    period_end: date | None = None,
    insurer_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
) -> Any:
    """Export T6 Renewal Performance as CSV."""
    report = WorkQueueService.generate_t6_renewal_performance(
        session=session,
        period_start=period_start,
        period_end=period_end,
        insurer_id=insurer_id,
        product_id=product_id,
    )
    return PlainTextResponse(
        content=WorkQueueService.t6_to_csv(report),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=t6-renewal-performance.csv"
        },
    )
