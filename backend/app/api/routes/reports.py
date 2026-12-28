"""Standard reports T1–T8 with JSON and permission-aware CSV export."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from app.api.deps import CurrentUser, FinanceUser, SessionDep
from app.models import ClaimStatus, QuotationStatus
from app.services.claim import ClaimService, T8ClaimsRegisterResponse
from app.services.policy_term import PolicyTermService, T2PolicyRegisterResponse
from app.services.quotation_placement import (
    QuotationPlacementService,
    T1BusinessProductionResponse,
    T7QuotationConversionResponse,
)
from app.services.settlement_commission import (
    SettlementCommissionService,
    T3PremiumAgeingResponse,
    T4PaymentRegisterResponse,
    T5CommissionReconciliationResponse,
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
        viewer=_current_user,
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
        viewer=_current_user,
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


@router.get("/t3-premium-ageing", response_model=T3PremiumAgeingResponse)
def read_t3_premium_ageing(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    as_of: date | None = None,
    client_id: uuid.UUID | None = None,
    insurer_id: uuid.UUID | None = None,
) -> Any:
    return SettlementCommissionService.generate_t3_premium_ageing(
        session=session, as_of=as_of, client_id=client_id, insurer_id=insurer_id
    )


@router.get("/t3-premium-ageing.csv", response_class=PlainTextResponse)
def export_t3_premium_ageing_csv(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    as_of: date | None = None,
    client_id: uuid.UUID | None = None,
    insurer_id: uuid.UUID | None = None,
) -> Any:
    report = SettlementCommissionService.generate_t3_premium_ageing(
        session=session, as_of=as_of, client_id=client_id, insurer_id=insurer_id
    )
    return PlainTextResponse(
        content=SettlementCommissionService.t3_to_csv(report),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=t3-premium-ageing.csv"},
    )


@router.get("/t4-payment-register", response_model=T4PaymentRegisterResponse)
def read_t4_payment_register(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    as_of: date | None = None,
    client_id: uuid.UUID | None = None,
    insurer_id: uuid.UUID | None = None,
) -> Any:
    return SettlementCommissionService.generate_t4_payment_register(
        session=session, as_of=as_of, client_id=client_id, insurer_id=insurer_id
    )


@router.get("/t4-payment-register.csv", response_class=PlainTextResponse)
def export_t4_payment_register_csv(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    as_of: date | None = None,
    client_id: uuid.UUID | None = None,
    insurer_id: uuid.UUID | None = None,
) -> Any:
    report = SettlementCommissionService.generate_t4_payment_register(
        session=session, as_of=as_of, client_id=client_id, insurer_id=insurer_id
    )
    return PlainTextResponse(
        content=SettlementCommissionService.t4_to_csv(report),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=t4-payment-register.csv"},
    )


@router.get(
    "/t5-commission-reconciliation", response_model=T5CommissionReconciliationResponse
)
def read_t5_commission_reconciliation(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    as_of: date | None = None,
    insurer_id: uuid.UUID | None = None,
) -> Any:
    return SettlementCommissionService.generate_t5_commission_reconciliation(
        session=session, as_of=as_of, insurer_id=insurer_id
    )


@router.get("/t5-commission-reconciliation.csv", response_class=PlainTextResponse)
def export_t5_commission_reconciliation_csv(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    as_of: date | None = None,
    insurer_id: uuid.UUID | None = None,
) -> Any:
    report = SettlementCommissionService.generate_t5_commission_reconciliation(
        session=session, as_of=as_of, insurer_id=insurer_id
    )
    return PlainTextResponse(
        content=SettlementCommissionService.t5_to_csv(report),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=t5-commission-reconciliation.csv"
        },
    )


@router.get("/t8-claims-register", response_model=T8ClaimsRegisterResponse)
def read_t8_claims_register(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    policy_id: uuid.UUID | None = None,
    status: ClaimStatus | None = None,
    owner_id: uuid.UUID | None = None,
) -> Any:
    """T8 Claims Register (permission-aware for medical claims)."""
    return ClaimService.generate_t8_claims_register(
        session=session,
        user=current_user,
        policy_id=policy_id,
        status=status,
        owner_id=owner_id,
    )


@router.get("/t8-claims-register.csv", response_class=PlainTextResponse)
def export_t8_claims_register_csv(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    policy_id: uuid.UUID | None = None,
    status: ClaimStatus | None = None,
    owner_id: uuid.UUID | None = None,
) -> Any:
    report = ClaimService.generate_t8_claims_register(
        session=session,
        user=current_user,
        policy_id=policy_id,
        status=status,
        owner_id=owner_id,
    )
    return PlainTextResponse(
        content=ClaimService.t8_to_csv(report),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=t8-claims-register.csv"},
    )
