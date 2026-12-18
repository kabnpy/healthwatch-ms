"""Quotation opportunities, immutable revisions, and direct/converted placement endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from app.api.deps import AgentUser, CurrentUser, SessionDep
from app.models import (
    PlacementRequestPublic,
    PlacementStatus,
    QuotationOpportunityPublic,
    QuotationRevisionPublic,
    QuotationStatus,
)
from app.services.quotation_placement import (
    ConfirmPlacementRequest,
    ConvertQuoteToPlacementRequest,
    DirectPlacementCreate,
    QuotationNotFoundError,
    QuotationOpportunityCreate,
    QuotationPlacementService,
    QuotationRevisionCreate,
    QuotationValidationError,
)

router = APIRouter()


@router.get("/opportunities", response_model=list[QuotationOpportunityPublic])
def list_quotation_opportunities(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    client_id: uuid.UUID | None = None,
    status: QuotationStatus | None = None,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    opps = QuotationPlacementService.list_opportunities(
        session=session, client_id=client_id, status=status, skip=skip, limit=limit
    )
    return [QuotationOpportunityPublic.model_validate(o.model_dump()) for o in opps]


@router.post("/opportunities", response_model=QuotationOpportunityPublic)
def create_quotation_opportunity(
    *,
    session: SessionDep,
    current_user: AgentUser,
    req: QuotationOpportunityCreate,
) -> Any:
    try:
        opp = QuotationPlacementService.create_opportunity(
            session=session, req=req, actor=current_user
        )
        return QuotationOpportunityPublic.model_validate(opp.model_dump())
    except QuotationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post(
    "/opportunities/{opportunity_id}/revisions",
    response_model=QuotationRevisionPublic,
)
def add_quotation_revision(
    *,
    session: SessionDep,
    current_user: AgentUser,
    opportunity_id: uuid.UUID,
    req: QuotationRevisionCreate,
) -> Any:
    try:
        rev = QuotationPlacementService.add_revision(
            session=session, opportunity_id=opportunity_id, req=req, actor=current_user
        )
        return QuotationRevisionPublic.model_validate(rev.model_dump())
    except QuotationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except QuotationValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get(
    "/opportunities/{opportunity_id}/revisions",
    response_model=list[QuotationRevisionPublic],
)
def read_quotation_revisions(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    opportunity_id: uuid.UUID,
) -> Any:
    revs = QuotationPlacementService.list_revisions(
        session=session, opportunity_id=opportunity_id
    )
    return [QuotationRevisionPublic.model_validate(r.model_dump()) for r in revs]


@router.post(
    "/opportunities/{opportunity_id}/revisions/{revision_id}/accept",
    response_model=QuotationRevisionPublic,
)
def accept_quotation_revision(
    *,
    session: SessionDep,
    current_user: AgentUser,
    opportunity_id: uuid.UUID,
    revision_id: uuid.UUID,
) -> Any:
    try:
        rev = QuotationPlacementService.accept_revision(
            session=session,
            opportunity_id=opportunity_id,
            revision_id=revision_id,
            actor=current_user,
        )
        return QuotationRevisionPublic.model_validate(rev.model_dump())
    except QuotationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except QuotationValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get(
    "/opportunities/{opportunity_id}/revisions/{revision_id}/preview-html",
    response_class=HTMLResponse,
)
def preview_quotation_html(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    opportunity_id: uuid.UUID,
    revision_id: uuid.UUID,
) -> Any:
    from app.models import DocumentJobResourceType, QuotationRevision
    from app.services.document_renderer import (
        DocumentRenderer,
        DocumentResourceNotFoundError,
    )

    rev = session.get(QuotationRevision, revision_id)
    if not rev or rev.opportunity_id != opportunity_id or rev.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Quotation revision not found.")
    try:
        rendered = DocumentRenderer.preview_html(
            session=session,
            resource_type=DocumentJobResourceType.QUOTATION,
            resource_id=revision_id,
        )
        return HTMLResponse(content=rendered.html)
    except DocumentResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post(
    "/opportunities/{opportunity_id}/convert",
    response_model=PlacementRequestPublic,
)
def convert_quotation_to_placement(
    *,
    session: SessionDep,
    current_user: AgentUser,
    opportunity_id: uuid.UUID,
    req: ConvertQuoteToPlacementRequest,
) -> Any:
    try:
        plc = QuotationPlacementService.convert_accepted_to_placement(
            session=session,
            opportunity_id=opportunity_id,
            req=req,
            actor=current_user,
        )
        return PlacementRequestPublic.model_validate(plc.model_dump())
    except QuotationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except QuotationValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/placements", response_model=list[PlacementRequestPublic])
def list_placements(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    client_id: uuid.UUID | None = None,
    status: PlacementStatus | None = None,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    plcs = QuotationPlacementService.list_placements(
        session=session, client_id=client_id, status=status, skip=skip, limit=limit
    )
    return [PlacementRequestPublic.model_validate(p.model_dump()) for p in plcs]


@router.post("/placements/direct", response_model=PlacementRequestPublic)
def create_direct_placement(
    *,
    session: SessionDep,
    current_user: AgentUser,
    req: DirectPlacementCreate,
) -> Any:
    try:
        plc = QuotationPlacementService.create_direct_placement(
            session=session, req=req, actor=current_user
        )
        return PlacementRequestPublic.model_validate(plc.model_dump())
    except QuotationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except QuotationValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/placements/{placement_id}/submit", response_model=PlacementRequestPublic)
def submit_placement(
    *,
    session: SessionDep,
    _current_user: AgentUser,
    placement_id: uuid.UUID,
) -> Any:
    try:
        plc = QuotationPlacementService.submit_placement_to_carrier(
            session=session, placement_id=placement_id
        )
        return PlacementRequestPublic.model_validate(plc.model_dump())
    except QuotationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post(
    "/placements/{placement_id}/confirm", response_model=PlacementRequestPublic
)
def confirm_placement(
    *,
    session: SessionDep,
    current_user: AgentUser,
    placement_id: uuid.UUID,
    req: ConfirmPlacementRequest,
) -> Any:
    try:
        plc = QuotationPlacementService.confirm_placement(
            session=session,
            placement_id=placement_id,
            req=req,
            actor=current_user,
        )
        return PlacementRequestPublic.model_validate(plc.model_dump())
    except QuotationNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except QuotationValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
