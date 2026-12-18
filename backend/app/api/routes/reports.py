"""Standard reports T1–T8 with JSON and permission-aware CSV export."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from app.api.deps import CurrentUser, SessionDep
from app.models import QuotationStatus
from app.services.policy_term import PolicyTermService, T2PolicyRegisterResponse
from app.services.quotation_placement import (
    QuotationPlacementService,
    T1BusinessProductionResponse,
    T7QuotationConversionResponse,
)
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


@router.get("/t1-business-production", response_model=T1BusinessProductionResponse)
def read_t1_business_production(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    period_start: date | None = None,
    period_end: date | None = None,
    insurer_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
) -> Any:
    """T1 Business Production: confirmed new business and renewal transactions."""
    return QuotationPlacementService.generate_t1_business_production(
        session=session,
        period_start=period_start,
        period_end=period_end,
        insurer_id=insurer_id,
        product_id=product_id,
    )


@router.get("/t1-business-production.csv", response_class=PlainTextResponse)
def export_t1_business_production_csv(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    period_start: date | None = None,
    period_end: date | None = None,
    insurer_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
) -> Any:
    report = QuotationPlacementService.generate_t1_business_production(
        session=session,
        period_start=period_start,
        period_end=period_end,
        insurer_id=insurer_id,
        product_id=product_id,
    )
    return PlainTextResponse(
        content=QuotationPlacementService.t1_to_csv(report),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=t1-business-production.csv"
        },
    )


@router.get("/t7-quotation-conversion", response_model=T7QuotationConversionResponse)
def read_t7_quotation_conversion(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    owner_id: uuid.UUID | None = None,
    status: QuotationStatus | None = None,
) -> Any:
    """T7 Quotation Conversion: counts each opportunity once and excludes direct placements."""
    return QuotationPlacementService.generate_t7_quotation_conversion(
        session=session,
        owner_id=owner_id,
        status=status,
    )


@router.get("/t7-quotation-conversion.csv", response_class=PlainTextResponse)
def export_t7_quotation_conversion_csv(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    owner_id: uuid.UUID | None = None,
    status: QuotationStatus | None = None,
) -> Any:
    report = QuotationPlacementService.generate_t7_quotation_conversion(
        session=session,
        owner_id=owner_id,
        status=status,
    )
    return PlainTextResponse(
        content=QuotationPlacementService.t7_to_csv(report),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=t7-quotation-conversion.csv"
        },
    )
