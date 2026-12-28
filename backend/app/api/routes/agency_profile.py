from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.deps import AdminUser, CurrentUser, SessionDep
from app.models import (
    AgencyProfileBrandingPublic,
    AgencyProfilePublic,
    AgencyProfileUpdate,
    SecurityAuditLogsPublic,
)
from app.services.agency_profile import (
    AgencyProfileService,
    AgencyProfileValidationError,
)

router = APIRouter()


@router.get("/branding", response_model=AgencyProfileBrandingPublic)
def read_public_branding(session: SessionDep) -> Any:
    """Retrieve non-sensitive agency branding for login and shell headers."""
    profile = AgencyProfileService.get_profile(session)
    return AgencyProfileBrandingPublic(
        agency_name=profile.agency_name,
        tagline=profile.tagline,
        currency=profile.currency,
        business_timezone=profile.business_timezone,
    )


@router.get("/", response_model=AgencyProfilePublic)
def read_agency_profile(session: SessionDep, _current_user: CurrentUser) -> Any:
    """Retrieve full agency configuration for authenticated staff."""
    return AgencyProfileService.get_profile(session)


@router.put("/", response_model=AgencyProfilePublic)
def update_agency_profile(
    *,
    session: SessionDep,
    current_user: AdminUser,
    profile_in: AgencyProfileUpdate,
) -> Any:
    """Update agency identity, branding, numbering, and operational defaults (Admin only)."""
    try:
        return AgencyProfileService.update_profile(
            session=session,
            profile_in=profile_in,
            actor=current_user,
        )
    except AgencyProfileValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/audit-logs", response_model=SecurityAuditLogsPublic)
def read_security_audit_logs(
    *,
    session: SessionDep,
    _current_user: AdminUser,
    skip: int = 0,
    limit: int = 100,
    event_type: str | None = None,
    target_type: str | None = None,
) -> Any:
    """List append-only security, authority, and sensitive-access audit logs (Admin only)."""
    logs, count = AgencyProfileService.list_audit_logs(
        session=session,
        skip=skip,
        limit=limit,
        event_type=event_type,
        target_type=target_type,
    )
    return SecurityAuditLogsPublic.model_validate({"data": logs, "count": count})
