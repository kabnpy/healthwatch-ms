"""Shared operational work queue and expiry desk endpoints."""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException

from app.api.deps import AgentUser, CurrentUser, SessionDep
from app.models import (
    WorkQueueCategory,
    WorkQueueItemCreate,
    WorkQueueItemPublic,
    WorkQueueItemsPublic,
    WorkQueueItemUpdate,
    WorkQueueStatus,
)
from app.services.work_queue import (
    ExpiryDeskResponse,
    WorkQueueNotFoundError,
    WorkQueueService,
    WorkQueueValidationError,
)

router = APIRouter()


@router.get("/expiry-desk", response_model=ExpiryDeskResponse)
def read_expiry_desk(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    as_of: date | None = None,
    lead_days: int = 30,
    insurer_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    include_non_renewable: bool = True,
) -> Any:
    """Read-only expiry desk across overdue, 0-30, 31-60, 61-90 day buckets."""
    return WorkQueueService.get_expiry_desk(
        session=session,
        as_of=as_of,
        lead_days=lead_days,
        insurer_id=insurer_id,
        product_id=product_id,
        include_non_renewable=include_non_renewable,
    )


@router.get("/", response_model=WorkQueueItemsPublic)
def read_work_queue(
    *,
    session: SessionDep,
    _current_user: CurrentUser,
    owner_id: uuid.UUID | None = None,
    insurer_id: uuid.UUID | None = None,
    product_id: uuid.UUID | None = None,
    category: WorkQueueCategory | None = None,
    status: WorkQueueStatus | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
    skip: int = 0,
    limit: int = 200,
) -> Any:
    """List operational work queue items with owner, insurer, product, category, and period filters."""
    items, count = WorkQueueService.list_items(
        session=session,
        owner_id=owner_id,
        insurer_id=insurer_id,
        product_id=product_id,
        category=category,
        status=status,
        due_from=due_from,
        due_to=due_to,
        skip=skip,
        limit=limit,
    )
    return WorkQueueItemsPublic(
        data=[WorkQueueItemPublic.model_validate(i.model_dump()) for i in items],
        count=count,
    )


@router.post("/", response_model=WorkQueueItemPublic)
def create_work_queue_item(
    *,
    session: SessionDep,
    current_user: AgentUser,
    item_in: WorkQueueItemCreate,
) -> Any:
    """Create a work queue item (defaults owner to creating staff member; never establishes cover)."""
    try:
        item = WorkQueueService.create_item(
            session=session, item_in=item_in, actor=current_user
        )
        return WorkQueueItemPublic.model_validate(item.model_dump())
    except WorkQueueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except WorkQueueValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.patch("/{id}", response_model=WorkQueueItemPublic)
def update_work_queue_item(
    *,
    session: SessionDep,
    current_user: AgentUser,
    id: uuid.UUID,
    item_in: WorkQueueItemUpdate,
) -> Any:
    """Update status, next action, due date, or reassign owner while preserving reassignment history."""
    try:
        item = WorkQueueService.update_item(
            session=session, item_id=id, item_in=item_in, actor=current_user
        )
        return WorkQueueItemPublic.model_validate(item.model_dump())
    except WorkQueueNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except WorkQueueValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
