import uuid
from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.deps import (
    AdminUser,
    CurrentUser,
    SessionDep,
)
from app.core.config import settings
from app.models import (
    Message,
    UpdatePassword,
    UserCreate,
    UserPublic,
    UserRegister,
    UserRole,
    UsersPublic,
    UserUpdate,
    UserUpdateMe,
)
from app.services.agency_profile import AgencyProfileService
from app.services.user import (
    UserConflictError,
    UserValidationError,
    user_service,
)
from app.utils import generate_new_account_email, send_email

router = APIRouter()


@router.get(
    "/",
    response_model=UsersPublic,
)
def read_users(
    session: SessionDep,
    _current_user: AdminUser,
    skip: int = 0,
    limit: int = 100,
) -> Any:
    """
    Retrieve users.
    """
    users, count = user_service.list_users(session=session, skip=skip, limit=limit)
    return UsersPublic.model_validate({"data": users, "count": count})


@router.post(
    "/",
    response_model=UserPublic,
)
def create_user(
    *, session: SessionDep, current_user: AdminUser, user_in: UserCreate
) -> Any:
    """
    Create new user.
    """
    try:
        user = user_service.create_user(session=session, user_create=user_in)
    except UserConflictError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    AgencyProfileService.record_audit_event(
        session=session,
        event_type="user_created",
        actor=current_user,
        target_type="User",
        target_id=str(user.id),
        details={
            "email": user.email,
            "role": user.role.value,
            "is_active": user.is_active,
            "can_access_kyc": user.can_access_kyc,
            "can_access_medical": user.can_access_medical,
        },
    )

    if settings.emails_enabled and user_in.email:
        email_data = generate_new_account_email(
            email_to=user_in.email, username=user_in.email, password=user_in.password
        )
        send_email(
            email_to=user_in.email,
            subject=email_data.subject,
            html_content=email_data.html_content,
        )
    return user


@router.patch("/me", response_model=UserPublic)
def update_user_me(
    *, session: SessionDep, user_in: UserUpdateMe, current_user: CurrentUser
) -> Any:
    """
    Update own user.
    """
    try:
        return user_service.update_user(
            session=session, db_user=current_user, user_in=user_in
        )
    except UserConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.patch("/me/password", response_model=Message)
def update_password_me(
    *, session: SessionDep, body: UpdatePassword, current_user: CurrentUser
) -> Any:
    """
    Update own password.
    """
    try:
        user_service.update_password(
            session=session,
            db_user=current_user,
            current_password=body.current_password,
            new_password=body.new_password,
        )
    except UserValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return Message(message="Password updated successfully")


@router.get("/me", response_model=UserPublic)
def read_user_me(current_user: CurrentUser) -> Any:
    """
    Get current user.
    """
    return current_user


@router.delete("/me", response_model=Message)
def delete_user_me(session: SessionDep, current_user: CurrentUser) -> Any:
    """
    Delete own user.
    """
    if current_user.is_superuser:
        raise HTTPException(
            status_code=403, detail="Super users are not allowed to delete themselves"
        )
    user_service.delete_user(session=session, db_user=current_user)
    return Message(message="User deleted successfully")


@router.post("/signup", response_model=UserPublic)
def register_user(session: SessionDep, user_in: UserRegister) -> Any:
    """
    Create new user without the need to be logged in.
    """
    user_create = UserCreate.model_validate(user_in)
    try:
        return user_service.create_user(session=session, user_create=user_create)
    except UserConflictError:
        raise HTTPException(
            status_code=400,
            detail="The user with this email already exists in the system",
        )


@router.get("/{user_id}", response_model=UserPublic)
def read_user_by_id(
    user_id: uuid.UUID, session: SessionDep, current_user: CurrentUser
) -> Any:
    """
    Get a specific user by id.
    """
    user = user_service.get_user_by_id(session=session, user_id=user_id)
    if user == current_user:
        return user
    if not current_user.is_superuser and current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=403,
            detail="The user doesn't have enough privileges",
        )
    return user


@router.patch(
    "/{user_id}",
    response_model=UserPublic,
)
def update_user(
    *,
    session: SessionDep,
    current_user: AdminUser,
    user_id: uuid.UUID,
    user_in: UserUpdate,
) -> Any:
    """
    Update a user.
    """
    db_user = user_service.get_user_by_id(session=session, user_id=user_id)
    if not db_user:
        raise HTTPException(
            status_code=404,
            detail="The user with this id does not exist in the system",
        )
    before = {
        "role": db_user.role.value,
        "is_active": db_user.is_active,
        "is_superuser": db_user.is_superuser,
        "can_access_kyc": db_user.can_access_kyc,
        "can_access_medical": db_user.can_access_medical,
    }
    try:
        updated = user_service.update_user(
            session=session, db_user=db_user, user_in=user_in
        )
    except UserConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    after = {
        "role": updated.role.value,
        "is_active": updated.is_active,
        "is_superuser": updated.is_superuser,
        "can_access_kyc": updated.can_access_kyc,
        "can_access_medical": updated.can_access_medical,
    }
    changes = {
        k: {"from": before[k], "to": after[k]} for k in before if before[k] != after[k]
    }
    if changes:
        event_type = (
            "user_deactivated"
            if "is_active" in changes and not after["is_active"]
            else (
                "user_activated"
                if "is_active" in changes and after["is_active"]
                else "role_or_permission_changed"
            )
        )
        AgencyProfileService.record_audit_event(
            session=session,
            event_type=event_type,
            actor=current_user,
            target_type="User",
            target_id=str(updated.id),
            details={"email": updated.email, "changes": changes},
        )
    return updated


@router.delete("/{user_id}")
def delete_user(
    session: SessionDep, current_user: AdminUser, user_id: uuid.UUID
) -> Message:
    """
    Delete a user.
    """
    user = user_service.get_user_by_id(session=session, user_id=user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user == current_user:
        raise HTTPException(
            status_code=403, detail="Super users are not allowed to delete themselves"
        )
    deleted_email = user.email
    deleted_id = str(user.id)
    user_service.delete_user(session=session, db_user=user)
    AgencyProfileService.record_audit_event(
        session=session,
        event_type="user_deleted",
        actor=current_user,
        target_type="User",
        target_id=deleted_id,
        details={"email": deleted_email},
    )
    return Message(message="User deleted successfully")
