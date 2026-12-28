import uuid
from typing import Any

from fastapi import APIRouter, status

from app.api.deps import AnyStaff, CurrentUser, SessionDep
from app.models import (
    ActivitiesPublic,
    ActivityCreate,
    ActivityPublic,
)
from app.services.portfolio import portfolio_service

router = APIRouter()


@router.get("/", response_model=ActivitiesPublic)
def read_activities(
    session: SessionDep,
    _current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
    client_id: uuid.UUID | None = None,
    policy_id: uuid.UUID | None = None,
    renewal_id: uuid.UUID | None = None,
    claim_id: uuid.UUID | None = None,
) -> Any:
    """Retrieve operational timeline activities for a client, policy, renewal, or claim."""
    activities, count = portfolio_service.list_activities(
        session=session,
        skip=skip,
        limit=limit,
        client_id=client_id,
        policy_id=policy_id,
        renewal_id=renewal_id,
        claim_id=claim_id,
    )
    return ActivitiesPublic.model_validate({"data": activities, "count": count})


@router.post("/", response_model=ActivityPublic, status_code=status.HTTP_201_CREATED)
def create_activity(
    *,
    session: SessionDep,
    current_user: AnyStaff,
    activity_in: ActivityCreate,
) -> Any:
    """Append a communication note, call, meeting, or reminder to the operational history."""
    return portfolio_service.create_activity(
        session=session, activity_in=activity_in, created_by_id=current_user.id
    )
