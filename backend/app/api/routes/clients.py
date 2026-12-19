import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlmodel import col, func, select

from app.api.deps import AdminUser, AgentUser, CurrentUser, SessionDep
from app.models import (
    ClientCreate,
    ClientPublic,
    ClientRelationshipCreate,
    ClientRelationshipPublic,
    ClientRelationshipsPublic,
    ClientsPublic,
    ClientUpdate,
    KycEvidenceItemCreate,
    KycEvidenceItemPublic,
    KycEvidenceItemsPublic,
    KycEvidenceItemUpdate,
    KycReadinessPublic,
    Message,
    Policy,
    PolicyStatus,
)
from app.services.client_intake import (
    ClientImportCommitResult,
    ClientImportPreviewResult,
    ClientImportRow,
    ClientIntakeAccessDeniedError,
    ClientIntakeConflictError,
    ClientIntakeNotFoundError,
    ClientIntakeService,
    ClientIntakeValidationError,
)
from app.services.portfolio import (
    PortfolioConflictError,
    PortfolioNotFoundError,
    portfolio_service,
)

router = APIRouter()


@router.get("/", response_model=ClientsPublic)
def read_clients(
    session: SessionDep, _current_user: CurrentUser, skip: int = 0, limit: int = 100
) -> Any:
    """
    Retrieve clients.
    """
    clients, count = portfolio_service.list_clients(
        session=session, skip=skip, limit=limit
    )
    return ClientsPublic(data=clients, count=count)


@router.get("/search", response_model=ClientsPublic)
def search_clients(
    session: SessionDep,
    _current_user: CurrentUser,
    q: str,
    limit: int = 50,
) -> Any:
    """Search clients by name, phone, KRA PIN, policy number, or vehicle registration."""
    matches = ClientIntakeService.search_clients(session=session, query=q, limit=limit)
    counts_by_client: dict[uuid.UUID, int] = {}
    if matches:
        match_ids = [c.id for c in matches]
        rows = session.exec(
            select(col(Policy.client_id), func.count(col(Policy.id)))
            .where(
                Policy.client_id.in_(match_ids),  # type: ignore[attr-defined]
                Policy.deleted_at.is_(None),  # type: ignore[union-attr]
                Policy.status == PolicyStatus.ACTIVE,
            )
            .group_by(col(Policy.client_id))
        ).all()
        counts_by_client = {cid: int(cnt) for cid, cnt in rows}
    public_rows = [
        ClientPublic.model_validate(
            {
                **c.model_dump(),
                "active_policy_count": counts_by_client.get(c.id, 0),
            }
        )
        for c in matches
    ]
    return ClientsPublic(data=public_rows, count=len(public_rows))


@router.post("/import/preview", response_model=ClientImportPreviewResult)
def preview_client_import(
    *,
    session: SessionDep,
    _current_user: AgentUser,
    rows: list[ClientImportRow],
) -> Any:
    """Validate import rows, identify exact matches, and flag possible duplicates."""
    return ClientIntakeService.preview_import(session=session, rows=rows)


@router.post("/import/commit", response_model=ClientImportCommitResult)
def commit_client_import(
    *,
    session: SessionDep,
    current_user: AgentUser,
    rows: list[ClientImportRow],
) -> Any:
    """Commit validated client import rows idempotently without conferring KYC verification."""
    return ClientIntakeService.commit_import(
        session=session, rows=rows, actor=current_user
    )


@router.get("/{id}", response_model=ClientPublic)
def read_client(session: SessionDep, _current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Get client by ID.
    """
    try:
        return portfolio_service.get_client_or_raise(session=session, client_id=id)
    except PortfolioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/", response_model=ClientPublic)
def create_client(
    *, session: SessionDep, _current_user: AgentUser, client_in: ClientCreate
) -> Any:
    """
    Create new client.
    """
    try:
        return portfolio_service.create_client(session=session, client_in=client_in)
    except PortfolioConflictError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/{id}", response_model=ClientPublic)
def update_client(
    *,
    session: SessionDep,
    _current_user: AgentUser,
    id: uuid.UUID,
    client_in: ClientUpdate,
) -> Any:
    """
    Update a client.
    """
    try:
        return portfolio_service.update_client(
            session=session, client_id=id, client_in=client_in
        )
    except PortfolioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/{id}", response_model=Message)
def delete_client(session: SessionDep, _current_user: AdminUser, id: uuid.UUID) -> Any:
    """
    Delete a client.
    """
    try:
        portfolio_service.delete_client(session=session, client_id=id)
    except PortfolioNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Message(message="Client deleted successfully")


@router.get("/{id}/relationships", response_model=ClientRelationshipsPublic)
def read_client_relationships(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    id: uuid.UUID,
) -> Any:
    """List distinct party relationships for a client without pooling balances."""
    rels = ClientIntakeService.list_relationships(session=session, client_id=id)
    return ClientRelationshipsPublic(data=rels, count=len(rels))


@router.post("/{id}/relationships", response_model=ClientRelationshipPublic)
def create_client_relationship(
    *,
    session: SessionDep,
    current_user: AgentUser,
    id: uuid.UUID,
    rel_in: ClientRelationshipCreate,
) -> Any:
    """Link an individual or company to a client under a distinct role."""
    try:
        return ClientIntakeService.create_relationship(
            session=session, client_id=id, rel_in=rel_in, actor=current_user
        )
    except ClientIntakeNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ClientIntakeConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ClientIntakeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.delete("/{id}/relationships/{relationship_id}", response_model=Message)
def delete_client_relationship(
    *,
    session: SessionDep,
    _current_user: AgentUser,
    id: uuid.UUID,
    relationship_id: uuid.UUID,
) -> Any:
    """Remove a client relationship link."""
    try:
        ClientIntakeService.delete_relationship(
            session=session, client_id=id, relationship_id=relationship_id
        )
    except ClientIntakeNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return Message(message="Relationship removed")


@router.get("/{id}/kyc", response_model=KycEvidenceItemsPublic)
def read_client_kyc(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    id: uuid.UUID,
) -> Any:
    """List KYC evidence items for a client (requires KYC permission or Admin)."""
    try:
        items = ClientIntakeService.list_kyc_items(
            session=session, client_id=id, user=current_user
        )
        return KycEvidenceItemsPublic(data=items, count=len(items))
    except ClientIntakeAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))


@router.post("/{id}/kyc", response_model=KycEvidenceItemPublic)
def create_client_kyc_item(
    *,
    session: SessionDep,
    current_user: AgentUser,
    id: uuid.UUID,
    item_in: KycEvidenceItemCreate,
) -> Any:
    """Create a KYC evidence requirement and open one follow-up if unresolved."""
    try:
        return ClientIntakeService.create_kyc_item(
            session=session, client_id=id, item_in=item_in, actor=current_user
        )
    except ClientIntakeAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ClientIntakeNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ClientIntakeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.patch("/{id}/kyc/{item_id}", response_model=KycEvidenceItemPublic)
def update_client_kyc_item(
    *,
    session: SessionDep,
    current_user: AgentUser,
    id: uuid.UUID,
    item_id: uuid.UUID,
    item_in: KycEvidenceItemUpdate,
) -> Any:
    """Transition a KYC evidence item across missing, collected, rejected, verified, or expired."""
    try:
        return ClientIntakeService.update_kyc_item(
            session=session,
            client_id=id,
            item_id=item_id,
            item_in=item_in,
            actor=current_user,
        )
    except ClientIntakeAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ClientIntakeNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ClientIntakeValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/{id}/kyc/readiness", response_model=KycReadinessPublic)
def read_client_kyc_readiness(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    id: uuid.UUID,
    action: str = "placement",
) -> Any:
    """Check whether required KYC evidence is verified and unexpired for a target action."""
    try:
        ClientIntakeService.assert_kyc_permission(
            session=session, user=current_user, client_id=id, action="readiness"
        )
    except ClientIntakeAccessDeniedError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    return ClientIntakeService.evaluate_readiness(
        session=session, client_id=id, action=action
    )
