import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.cover_access import check_cover_access
from app.api.deps import AdminUser, AgentUser, CurrentUser, SessionDep
from app.api.utils import prepare_policy_public, raise_policy_http_error
from app.models import (
    EndorsementCreate,
    Message,
    PoliciesPublic,
    PolicyCreateExtended,
    PolicyPublic,
    PolicyTermPublic,
    PolicyTermsPublic,
    PolicyUpdate,
    RiskNotePublic,
    RiskNotesPublic,
    UserRole,
    get_nairobi_today,
)
from app.services.policy import PolicyError, policy_service
from app.services.policy_term import (
    CarrierSwitchRequest,
    EffectiveCoverResponse,
    LegacyBackfillResult,
    PolicyNumberChangeRequest,
    PolicyTakeoverRequest,
    PolicyTermCancelRequest,
    PolicyTermConflictError,
    PolicyTermNotFoundError,
    PolicyTermReinstateRequest,
    PolicyTermService,
    PolicyTermValidationError,
)

router = APIRouter()


@router.get("/", response_model=PoliciesPublic)
def read_policies(
    session: SessionDep,
    _current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
    client_id: uuid.UUID | None = None,
) -> Any:
    """
    Retrieve policies.
    """
    policies, count = policy_service.list_policies(
        session=session,
        skip=skip,
        limit=limit,
        client_id=client_id,
        include_medical=_current_user.can_access_medical
        or _current_user.is_superuser
        or _current_user.role == UserRole.ADMIN,
    )
    return PoliciesPublic(
        data=[prepare_policy_public(p) for p in policies], count=count
    )


@router.get("/{id}", response_model=PolicyPublic)
def read_policy(session: SessionDep, _current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Get policy by ID.
    """
    try:
        check_cover_access(session, _current_user, policy_id=id)
        policy = policy_service.get_policy(session=session, policy_id=id)
    except PolicyError as exc:
        raise_policy_http_error(exc)
    return prepare_policy_public(policy)


@router.post("/", response_model=PolicyPublic)
def create_policy(
    *, session: SessionDep, current_user: AgentUser, policy_in: PolicyCreateExtended
) -> Any:
    """
    Create new policy with initial risk note.
    """
    try:
        check_cover_access(session, current_user, product_id=policy_in.product_id)
        policy = policy_service.create_policy(
            session=session,
            policy_in=policy_in,
            cover_snapshot=policy_in.cover_snapshot,
            coverage_start=policy_in.coverage_start,
            coverage_end=policy_in.coverage_end,
            current_user_id=current_user.id,
        )
    except PolicyError as exc:
        raise_policy_http_error(exc)
    return prepare_policy_public(policy)


@router.post("/{id}/endorsements", response_model=RiskNotePublic)
def create_endorsement(
    *,
    session: SessionDep,
    current_user: AgentUser,
    id: uuid.UUID,
    endorsement_in: EndorsementCreate,
) -> Any:
    """
    Create a policy endorsement.
    """
    try:
        return policy_service.create_endorsement(
            session=session,
            policy_id=id,
            updated_cover_snapshot=endorsement_in.cover_snapshot,
            change_description=endorsement_in.change_description,
            effective_date=endorsement_in.effective_date,
            current_user_id=current_user.id,
        )
    except PolicyError as exc:
        raise_policy_http_error(exc)


@router.put("/{id}", response_model=PolicyPublic)
def update_policy(
    *,
    session: SessionDep,
    _current_user: AgentUser,
    id: uuid.UUID,
    policy_in: PolicyUpdate,
) -> Any:
    """
    Update a policy container.
    """
    try:
        check_cover_access(session, _current_user, policy_id=id)
        if policy_in.product_id:
            check_cover_access(session, _current_user, product_id=policy_in.product_id)
        policy = policy_service.update_policy(
            session=session, policy_id=id, policy_in=policy_in
        )
    except PolicyError as exc:
        raise_policy_http_error(exc)
    return prepare_policy_public(policy)


@router.delete("/{id}", response_model=Message)
def delete_policy(session: SessionDep, _current_user: AdminUser, id: uuid.UUID) -> Any:
    """
    Delete a policy.
    """
    try:
        policy_service.delete_policy(session=session, policy_id=id)
    except PolicyError as exc:
        raise_policy_http_error(exc)
    return Message(message="Policy deleted successfully")


@router.get("/{id}/risk-notes", response_model=RiskNotesPublic)
def read_policy_risk_notes(
    session: SessionDep, _current_user: CurrentUser, id: uuid.UUID
) -> Any:
    """
    Get risk notes for a policy.
    """
    check_cover_access(session, _current_user, policy_id=id)
    risk_notes, count = policy_service.list_risk_notes(session=session, policy_id=id)
    return RiskNotesPublic(
        data=[RiskNotePublic.model_validate(rn) for rn in risk_notes], count=count
    )


@router.post("/takeover", response_model=PolicyTermPublic)
def takeover_policy(
    *,
    session: SessionDep,
    current_user: AgentUser,
    req: PolicyTakeoverRequest,
) -> Any:
    """Idempotently register an existing carrier policy and confirmed term without issuing a Risk Note or invoice."""
    try:
        check_cover_access(session, current_user, product_id=req.product_id)
        _policy, term, _created = PolicyTermService.takeover_policy(
            session=session, req=req, actor=current_user
        )
        return PolicyTermPublic.model_validate(term.model_dump())
    except PolicyTermNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PolicyTermValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/backfill-terms", response_model=LegacyBackfillResult)
def backfill_policy_terms(
    *,
    session: SessionDep,
    current_user: AdminUser,
    dry_run: bool = False,
) -> Any:
    """Repeatable backfill of confirmed PolicyTerm rows from evidenced RiskNotes and Renewals (Admin only)."""
    return PolicyTermService.backfill_legacy_terms(
        session=session, actor=current_user, dry_run=dry_run
    )


@router.get("/{id}/terms", response_model=PolicyTermsPublic)
def read_policy_terms(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    id: uuid.UUID,
) -> Any:
    """List all authoritative PolicyTerm records for a policy."""
    check_cover_access(session, _current_user, policy_id=id)
    terms = PolicyTermService.list_terms(session=session, policy_id=id)
    return PolicyTermsPublic(
        data=[PolicyTermPublic.model_validate(t.model_dump()) for t in terms],
        count=len(terms),
    )


@router.get("/{id}/effective-cover", response_model=EffectiveCoverResponse)
def read_effective_cover(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    id: uuid.UUID,
    as_of: date | None = None,
) -> Any:
    """Resolve confirmed cover effective on a chosen date, separating future terms and flagging gaps/overlaps."""
    try:
        check_cover_access(session, _current_user, policy_id=id)
        return PolicyTermService.get_effective_cover(
            session=session, policy_id=id, as_of=as_of or get_nairobi_today()
        )
    except PolicyTermNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{id}/terms/{term_id}/cancel", response_model=PolicyTermPublic)
def cancel_policy_term(
    *,
    session: SessionDep,
    current_user: AgentUser,
    id: uuid.UUID,
    term_id: uuid.UUID,
    req: PolicyTermCancelRequest,
) -> Any:
    """Cancel a confirmed PolicyTerm without generating a Risk Note."""
    try:
        check_cover_access(session, current_user, policy_id=id)
        term = PolicyTermService.cancel_term(
            session=session, policy_id=id, term_id=term_id, req=req, actor=current_user
        )
        return PolicyTermPublic.model_validate(term.model_dump())
    except PolicyTermNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PolicyTermValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/{id}/terms/{term_id}/reinstate", response_model=PolicyTermPublic)
def reinstate_policy_term(
    *,
    session: SessionDep,
    current_user: AgentUser,
    id: uuid.UUID,
    term_id: uuid.UUID,
    req: PolicyTermReinstateRequest,
) -> Any:
    """Reinstate a cancelled PolicyTerm with evidence while preserving the uninsured gap."""
    try:
        check_cover_access(session, current_user, policy_id=id)
        term = PolicyTermService.reinstate_term(
            session=session, policy_id=id, term_id=term_id, req=req, actor=current_user
        )
        return PolicyTermPublic.model_validate(term.model_dump())
    except PolicyTermNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PolicyTermValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/{id}/policy-number", response_model=PolicyPublic)
def change_policy_number(
    *,
    session: SessionDep,
    current_user: AgentUser,
    id: uuid.UUID,
    req: PolicyNumberChangeRequest,
) -> Any:
    """Update a policy's carrier number while preserving the full identifier history."""
    try:
        pol = PolicyTermService.change_policy_number(
            session=session, policy_id=id, req=req, actor=current_user
        )
        return prepare_policy_public(pol)
    except PolicyTermNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PolicyTermConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except PolicyTermValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post("/{id}/carrier-switch", response_model=PolicyPublic)
def carrier_switch_policy(
    *,
    session: SessionDep,
    current_user: AgentUser,
    id: uuid.UUID,
    req: CarrierSwitchRequest,
) -> Any:
    """Open a linked successor policy under a new carrier/product."""
    try:
        check_cover_access(session, current_user, policy_id=id)
        check_cover_access(session, current_user, product_id=req.new_product_id)
        new_pol, _term = PolicyTermService.carrier_switch(
            session=session, policy_id=id, req=req, actor=current_user
        )
        return prepare_policy_public(new_pol)
    except PolicyTermNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except PolicyTermValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
