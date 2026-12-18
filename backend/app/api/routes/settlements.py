"""Finance-authorized direct premium settlement and monthly commission reconciliation endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.deps import FinanceUser, SessionDep
from app.models import (
    CommissionAdjustmentPublic,
    CommissionAllocationPublic,
    CommissionEntitlementPublic,
    CommissionReceiptPublic,
    DirectSettlementAllocationPublic,
    DirectSettlementReceiptPublic,
    DirectSettlementReversalPublic,
    InsurerCommissionConfirmation,
    PremiumAdjustmentPublic,
    PremiumObligationPublic,
)
from app.services.settlement_commission import (
    CommissionAdjustmentCreate,
    CommissionAllocationCreate,
    CommissionEntitlementCreate,
    CommissionReceiptCreate,
    DirectSettlementAllocationCreate,
    DirectSettlementReceiptCreate,
    DirectSettlementReversalCreate,
    PremiumAdjustmentCreate,
    PremiumObligationCreate,
    SettlementCommissionService,
    SettlementConflictError,
    SettlementNotFoundError,
    SettlementValidationError,
)

router = APIRouter()


@router.get("/obligations", response_model=list[PremiumObligationPublic])
def list_premium_obligations(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    client_id: uuid.UUID | None = None,
    insurer_id: uuid.UUID | None = None,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    obls = SettlementCommissionService.list_obligations(
        session=session,
        client_id=client_id,
        insurer_id=insurer_id,
        skip=skip,
        limit=limit,
    )
    return [PremiumObligationPublic.model_validate(o.model_dump()) for o in obls]


@router.post("/obligations", response_model=PremiumObligationPublic)
def create_premium_obligation(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    req: PremiumObligationCreate,
) -> Any:
    try:
        obl = SettlementCommissionService.create_obligation(session=session, req=req)
        return PremiumObligationPublic.model_validate(obl.model_dump())
    except SettlementNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SettlementValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/direct-receipts", response_model=list[DirectSettlementReceiptPublic])
def list_direct_settlement_receipts(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    client_id: uuid.UUID | None = None,
    insurer_id: uuid.UUID | None = None,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    rcps = SettlementCommissionService.list_direct_receipts(
        session=session,
        client_id=client_id,
        insurer_id=insurer_id,
        skip=skip,
        limit=limit,
    )
    return [DirectSettlementReceiptPublic.model_validate(r.model_dump()) for r in rcps]


@router.post("/direct-receipts", response_model=DirectSettlementReceiptPublic)
def record_direct_settlement_receipt(
    *,
    session: SessionDep,
    current_user: FinanceUser,
    req: DirectSettlementReceiptCreate,
) -> Any:
    try:
        rcp = SettlementCommissionService.record_direct_receipt(
            session=session, req=req, actor=current_user
        )
        return DirectSettlementReceiptPublic.model_validate(rcp.model_dump())
    except SettlementNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SettlementValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/direct-allocations", response_model=DirectSettlementAllocationPublic)
def allocate_direct_settlement(
    *,
    session: SessionDep,
    current_user: FinanceUser,
    req: DirectSettlementAllocationCreate,
) -> Any:
    try:
        alloc = SettlementCommissionService.allocate_direct_receipt(
            session=session, req=req, actor=current_user
        )
        return DirectSettlementAllocationPublic.model_validate(alloc.model_dump())
    except SettlementNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SettlementConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except SettlementValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post(
    "/direct-receipts/{receipt_id}/reverse",
    response_model=DirectSettlementReversalPublic,
)
def reverse_direct_settlement(
    *,
    session: SessionDep,
    current_user: FinanceUser,
    receipt_id: uuid.UUID,
    req: DirectSettlementReversalCreate,
) -> Any:
    try:
        rev = SettlementCommissionService.reverse_direct_receipt(
            session=session, receipt_id=receipt_id, req=req, actor=current_user
        )
        return DirectSettlementReversalPublic.model_validate(rev.model_dump())
    except SettlementNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SettlementValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/adjustments", response_model=PremiumAdjustmentPublic)
def record_premium_adjustment(
    *,
    session: SessionDep,
    current_user: FinanceUser,
    req: PremiumAdjustmentCreate,
) -> Any:
    try:
        adj = SettlementCommissionService.record_premium_adjustment(
            session=session, req=req, actor=current_user
        )
        return PremiumAdjustmentPublic.model_validate(adj.model_dump())
    except SettlementConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except SettlementNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SettlementValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get(
    "/commissions/entitlements", response_model=list[CommissionEntitlementPublic]
)
def list_commission_entitlements(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    insurer_id: uuid.UUID | None = None,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    ents = SettlementCommissionService.list_commission_entitlements(
        session=session, insurer_id=insurer_id, skip=skip, limit=limit
    )
    return [CommissionEntitlementPublic.model_validate(e.model_dump()) for e in ents]


@router.post("/commissions/entitlements", response_model=CommissionEntitlementPublic)
def create_commission_entitlement(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    req: CommissionEntitlementCreate,
) -> Any:
    try:
        ent = SettlementCommissionService.create_entitlement(session=session, req=req)
        return CommissionEntitlementPublic.model_validate(ent.model_dump())
    except SettlementNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SettlementValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post(
    "/commissions/entitlements/{entitlement_id}/confirm",
    response_model=CommissionEntitlementPublic,
)
def confirm_commission(
    *,
    session: SessionDep,
    current_user: FinanceUser,
    entitlement_id: uuid.UUID,
    req: InsurerCommissionConfirmation,
) -> Any:
    try:
        return SettlementCommissionService.confirm_commission(
            session=session, entitlement_id=entitlement_id, req=req, actor=current_user
        )
    except SettlementNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except SettlementConflictError as exc:
        raise HTTPException(409, str(exc)) from exc
    except SettlementValidationError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.get("/commissions/receipts", response_model=list[CommissionReceiptPublic])
def list_commission_receipts(
    *,
    session: SessionDep,
    _current_user: FinanceUser,
    insurer_id: uuid.UUID | None = None,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    rcps = SettlementCommissionService.list_commission_receipts(
        session=session, insurer_id=insurer_id, skip=skip, limit=limit
    )
    return [CommissionReceiptPublic.model_validate(r.model_dump()) for r in rcps]


@router.post("/commissions/receipts", response_model=CommissionReceiptPublic)
def record_commission_receipt(
    *,
    session: SessionDep,
    current_user: FinanceUser,
    req: CommissionReceiptCreate,
) -> Any:
    try:
        rcp = SettlementCommissionService.record_commission_receipt(
            session=session, req=req, actor=current_user
        )
        return CommissionReceiptPublic.model_validate(rcp.model_dump())
    except SettlementNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SettlementValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/commissions/allocations", response_model=CommissionAllocationPublic)
def allocate_commission_receipt(
    *,
    session: SessionDep,
    current_user: FinanceUser,
    req: CommissionAllocationCreate,
) -> Any:
    try:
        alloc = SettlementCommissionService.allocate_commission_receipt(
            session=session, req=req, actor=current_user
        )
        return CommissionAllocationPublic.model_validate(alloc.model_dump())
    except SettlementNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SettlementConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except SettlementValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/commissions/adjustments", response_model=CommissionAdjustmentPublic)
def record_commission_adjustment(
    *,
    session: SessionDep,
    current_user: FinanceUser,
    req: CommissionAdjustmentCreate,
) -> Any:
    try:
        adj = SettlementCommissionService.record_commission_adjustment(
            session=session, req=req, actor=current_user
        )
        return CommissionAdjustmentPublic.model_validate(adj.model_dump())
    except SettlementNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except SettlementValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
