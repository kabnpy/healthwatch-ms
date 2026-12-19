"""Sensitive cover access shared by policy, placement and renewal routes."""

import uuid

from fastapi import HTTPException

from app.api.deps import SessionDep
from app.models import Policy, Product, User, UserRole
from app.services.agency_profile import AgencyProfileService


def can_view_medical(user: User) -> bool:
    return user.is_superuser or user.role == UserRole.ADMIN or user.can_access_medical


def can_view_product(user: User, product: Product | None) -> bool:
    return not (product and product.is_medical) or can_view_medical(user)


def check_cover_access(
    session: SessionDep,
    user: User,
    *,
    policy_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
) -> None:
    if policy_id:
        policy = session.get(Policy, policy_id)
        if not policy:
            raise HTTPException(404, "Policy not found")
        product_id = policy.product_id
    product = session.get(Product, product_id) if product_id else None
    if product and product.is_medical:
        allowed = can_view_product(user, product)
        AgencyProfileService.record_audit_event(
            session=session,
            actor=user,
            target_type="policy" if policy_id else "product",
            target_id=str(policy_id or product_id),
            event_type="medical_cover_access" if allowed else "medical_cover_denied",
        )
        if not allowed:
            raise HTTPException(403, "Medical access required")
