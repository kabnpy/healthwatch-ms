import uuid
from typing import Any, NoReturn

from fastapi import APIRouter, HTTPException, status

from app.api.cover_access import can_view_medical, check_cover_access
from app.api.deps import AgentUser, CurrentUser, SessionDep
from app.models import (
    RenewalBindCalculation,
    RenewalCreate,
    RenewalDecision,
    RenewalHorizonResponse,
    RenewalPublic,
    RenewalsPublic,
    RenewalStatus,
    RenewalTransition,
    RenewalUpdate,
)
from app.services.renewal import (
    RenewalConflictError,
    RenewalError,
    RenewalNotFoundError,
    RenewalService,
    RenewalValidationError,
)

router = APIRouter()


def _raise_http_for_renewal_error(exc: RenewalError) -> NoReturn:
    if isinstance(exc, RenewalNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, RenewalConflictError):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "error": "renewal_modified_concurrently",
                "message": str(exc),
                "current_version": exc.current_version,
                "provided_version": exc.provided_version,
            },
        )
    if isinstance(exc, RenewalValidationError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
    )


@router.get("/", response_model=RenewalsPublic)
def read_renewals(
    session: SessionDep,
    _current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
    policy_id: uuid.UUID | None = None,
    status: RenewalStatus | None = None,
) -> Any:
    """Retrieve renewals portfolio with status and policy filtering."""
    renewals = RenewalService.get_renewals(
        session=session,
        skip=skip,
        limit=limit,
        policy_id=policy_id,
        status=status,
        include_medical=can_view_medical(_current_user),
    )
    count = RenewalService.count_renewals(
        session=session,
        policy_id=policy_id,
        status=status,
        include_medical=can_view_medical(_current_user),
    )
    return RenewalsPublic(
        data=[RenewalPublic.model_validate(r) for r in renewals], count=count
    )


@router.get("/horizon", response_model=RenewalHorizonResponse)
def read_renewals_horizon(
    session: SessionDep,
    _current_user: CurrentUser,
) -> Any:
    """Retrieve renewal expiration horizon buckets across all active policies."""
    return RenewalService.get_horizon(
        session=session, include_medical=can_view_medical(_current_user)
    )


@router.get("/{id}", response_model=RenewalPublic)
def read_renewal(
    id: uuid.UUID,
    session: SessionDep,
    _current_user: CurrentUser,
) -> Any:
    """Get single renewal details by ID."""
    try:
        renewal = RenewalService.get_renewal(session=session, renewal_id=id)
        check_cover_access(session, _current_user, policy_id=renewal.policy_id)
        return renewal
    except RenewalError as exc:
        _raise_http_for_renewal_error(exc)


@router.post("/", response_model=RenewalPublic, status_code=status.HTTP_201_CREATED)
def create_renewal(
    *,
    session: SessionDep,
    _current_user: AgentUser,
    renewal_in: RenewalCreate,
) -> Any:
    """Initiate an annual renewal for a policy (enforces single active renewal invariant)."""
    try:
        check_cover_access(session, _current_user, policy_id=renewal_in.policy_id)
        return RenewalService.create_renewal(session=session, renewal_in=renewal_in)
    except RenewalError as exc:
        _raise_http_for_renewal_error(exc)


@router.patch("/{id}/transition", response_model=RenewalPublic)
def transition_renewal(
    *,
    id: uuid.UUID,
    session: SessionDep,
    current_user: AgentUser,
    transition_in: RenewalTransition,
) -> Any:
    """
    Execute a workflow state transition under Optimistic Concurrency Control (OCC).
    Returns 409 Conflict if renewal version differs from expected version.
    """
    try:
        read_renewal(id, session, current_user)
        return RenewalService.transition_renewal(
            session=session,
            renewal_id=id,
            transition_in=transition_in,
            current_user_id=current_user.id,
        )
    except RenewalError as exc:
        _raise_http_for_renewal_error(exc)


@router.patch("/{id}", response_model=RenewalPublic)
def update_renewal(
    *,
    id: uuid.UUID,
    session: SessionDep,
    _current_user: AgentUser,
    renewal_in: RenewalUpdate,
) -> Any:
    """Update renewal metadata with OCC verification."""
    try:
        read_renewal(id, session, _current_user)
        return RenewalService.update_renewal(
            session=session, renewal_id=id, renewal_in=renewal_in
        )
    except RenewalError as exc:
        _raise_http_for_renewal_error(exc)


@router.post("/{id}/bind-calculation", response_model=RenewalPublic)
def bind_calculation(
    *,
    id: uuid.UUID,
    session: SessionDep,
    _current_user: AgentUser,
    bind_in: RenewalBindCalculation,
) -> Any:
    """Bind a PremiumCalculation to a Renewal with OCC verification."""
    try:
        read_renewal(id, session, _current_user)
        return RenewalService.bind_calculation(
            session=session, renewal_id=id, bind_in=bind_in
        )
    except RenewalError as exc:
        _raise_http_for_renewal_error(exc)


@router.get("/{id}/decisions", response_model=list[RenewalDecision])
def read_renewal_decisions(
    id: uuid.UUID, session: SessionDep, _current_user: CurrentUser
) -> Any:
    """Read immutable versions of terms and evidence in decision order."""
    try:
        renewal = RenewalService.get_renewal(session=session, renewal_id=id)
    except RenewalError as exc:
        _raise_http_for_renewal_error(exc)
    check_cover_access(session, _current_user, policy_id=renewal.policy_id)
    return RenewalService.get_decisions(session=session, renewal_id=id)


@router.get("/{id}/comparison")
def read_renewal_comparison(
    id: uuid.UUID, session: SessionDep, _current_user: CurrentUser
) -> dict[str, Any]:
    """Compare expiring term/RiskNote against proposed/agreed renewal terms; mark omitted benefits as 'unknown'."""
    from app.models import Policy, RiskNote, RiskNoteStatus
    from app.services.policy_term import PolicyTermService

    try:
        renewal = RenewalService.get_renewal(session=session, renewal_id=id)
    except RenewalError as exc:
        _raise_http_for_renewal_error(exc)

    check_cover_access(session, _current_user, policy_id=renewal.policy_id)
    policy = session.get(Policy, renewal.policy_id)
    terms = PolicyTermService.list_terms(session=session, policy_id=renewal.policy_id)
    expiring_term = terms[-1] if terms else None
    prior_cover = expiring_term.agreed_cover if expiring_term else {}
    if not prior_cover and policy:
        from sqlmodel import col, select

        rn = session.exec(
            select(RiskNote)
            .where(
                RiskNote.policy_id == policy.id,
                RiskNote.status == RiskNoteStatus.ISSUED,
                col(RiskNote.deleted_at).is_(None),
            )
            .order_by(RiskNote.created_at.desc())  # type: ignore[attr-defined]
        ).first()
        if rn and rn.cover_snapshot:
            prior_cover = rn.cover_snapshot

    prior_benefits = dict(prior_cover.get("benefits") or {})
    quoted_terms = dict(getattr(renewal, "quoted_terms", None) or {})
    proposed_benefits = dict(quoted_terms.get("benefits") or {})
    benefit_comparison: dict[str, dict[str, Any]] = {}
    for key in sorted(set(prior_benefits.keys()) | set(proposed_benefits.keys())):
        benefit_comparison[key] = {
            "expiring": prior_benefits.get(key, "unknown"),
            "proposed": proposed_benefits.get(key, "unknown"),
        }

    return {
        "renewal_id": str(renewal.id),
        "policy_id": str(renewal.policy_id),
        "expiring_premium": (
            str(expiring_term.total_premium)
            if expiring_term and expiring_term.total_premium is not None
            else None
        ),
        "proposed_premium": (
            str(renewal.proposed_premium)
            if renewal.proposed_premium is not None
            else None
        ),
        "agreed_premium": (
            str(renewal.agreed_premium) if renewal.agreed_premium is not None else None
        ),
        "expiring_coverage_start": (
            expiring_term.coverage_start.isoformat() if expiring_term else None
        ),
        "expiring_coverage_end": (
            expiring_term.coverage_end.isoformat() if expiring_term else None
        ),
        "expiring_sum_insured": (
            str(expiring_term.sum_insured)
            if expiring_term and expiring_term.sum_insured is not None
            else "unknown"
        ),
        "proposed_sum_insured": (
            str(quoted_terms.get("sum_insured"))
            if quoted_terms.get("sum_insured") is not None
            else "unknown"
        ),
        "excesses": {
            "expiring": prior_cover.get("excesses") or "unknown",
            "proposed": quoted_terms.get("excesses") or "unknown",
        },
        "renewal_period_start": (
            renewal.renewal_period_start.isoformat()
            if renewal.renewal_period_start
            else None
        ),
        "renewal_period_end": (
            renewal.renewal_period_end.isoformat()
            if renewal.renewal_period_end
            else None
        ),
        "benefits": benefit_comparison,
    }


@router.get("/{id}/invitation-html")
def preview_renewal_invitation_html(
    id: uuid.UUID, session: SessionDep, _current_user: CurrentUser
) -> Any:
    """Render branded renewal invitation HTML from reviewed renewal terms."""
    from fastapi.responses import HTMLResponse

    from app.models import DocumentJobResourceType
    from app.services.document_renderer import (
        DocumentRenderer,
        DocumentResourceNotFoundError,
    )

    try:
        renewal = RenewalService.get_renewal(session=session, renewal_id=id)
        check_cover_access(session, _current_user, policy_id=renewal.policy_id)
        rendered = DocumentRenderer.preview_html(
            session=session,
            resource_type=DocumentJobResourceType.INVITATION,
            resource_id=id,
        )
        return HTMLResponse(content=rendered.html)
    except (DocumentResourceNotFoundError, RenewalNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))
