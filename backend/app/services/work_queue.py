"""Phase 4 service: expiry desk, shared operational work queue, and T6 renewal performance."""

import csv
import io
import uuid
from datetime import date

from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from app.models import (
    Activity,
    ActivityType,
    Client,
    Insurer,
    Policy,
    PolicyStatus,
    PolicyTerm,
    PolicyTermStatus,
    Product,
    Renewal,
    RenewalStatus,
    User,
    WorkQueueCategory,
    WorkQueueItem,
    WorkQueueItemCreate,
    WorkQueueItemUpdate,
    WorkQueueStatus,
    get_datetime_utc,
    get_nairobi_today,
)


class WorkQueueError(Exception):
    """Base error for work queue operations."""


class WorkQueueNotFoundError(WorkQueueError):
    """Raised when a work queue item or referenced entity does not exist."""


class WorkQueueValidationError(WorkQueueError):
    """Raised when work queue input fails validation."""


class ExpiryDeskEntry(BaseModel):
    policy_id: uuid.UUID
    policy_number: str
    term_id: uuid.UUID
    client_id: uuid.UUID
    client_name: str
    insurer_id: uuid.UUID | None = None
    insurer_name: str | None = None
    product_id: uuid.UUID | None = None
    product_name: str | None = None
    coverage_end: date
    days_until_expiry: int
    bucket: str  # overdue | 0_30 | 31_60 | 61_90 | beyond_90
    is_renewable: bool
    suppress_routine_renewal_task: bool
    open_renewal_id: uuid.UUID | None = None
    open_renewal_status: str | None = None


class ExpiryDeskResponse(BaseModel):
    as_of: date
    lead_days: int
    counts_by_bucket: dict[str, int]
    items: list[ExpiryDeskEntry]


class T6RenewalPerformanceRow(BaseModel):
    policy_id: uuid.UUID
    policy_number: str
    client_id: uuid.UUID
    client_name: str
    insurer_name: str | None = None
    product_name: str | None = None
    expiry_date: date
    outcome: str  # eligible_unstarted | in_progress | renewed | lost
    renewal_id: uuid.UUID | None = None
    loss_reason: str | None = None


class T6RenewalPerformanceResponse(BaseModel):
    period_start: date | None = None
    period_end: date | None = None
    eligible_expiries: int
    in_progress_count: int
    renewed_count: int
    lost_count: int
    rows: list[T6RenewalPerformanceRow] = Field(default_factory=list)


def _classify_expiry_bucket(days_until: int, *, lead_days: int = 30) -> str:
    if days_until < 0:
        return "overdue"
    if days_until <= lead_days:
        return "0_30"
    if days_until <= 60:
        return "31_60"
    if days_until <= 90:
        return "61_90"
    return "beyond_90"


def _is_policy_renewable(policy: Policy, product: Product | None) -> bool:
    if policy.is_renewable is not None:
        return bool(policy.is_renewable)
    if product is not None:
        return bool(product.default_renewable)
    return True


class WorkQueueService:
    """Owns shared operational work queue, read-only expiry desk, and T6 renewal performance."""

    @staticmethod
    def create_item(
        *,
        session: Session,
        item_in: WorkQueueItemCreate,
        actor: User,
    ) -> WorkQueueItem:
        if not item_in.next_action.strip():
            raise WorkQueueValidationError("next_action is required.")
        client = session.get(Client, item_in.client_id)
        if not client or client.deleted_at is not None:
            raise WorkQueueNotFoundError("Client not found.")

        insurer_id = item_in.insurer_id
        product_id = item_in.product_id
        if item_in.policy_id and (product_id is None or insurer_id is None):
            policy = session.get(Policy, item_in.policy_id)
            if policy and policy.product_id:
                product_id = product_id or policy.product_id
                product = session.get(Product, policy.product_id)
                if product:
                    insurer_id = insurer_id or product.insurer_id

        item = WorkQueueItem(
            category=item_in.category,
            status=WorkQueueStatus.OPEN,
            client_id=item_in.client_id,
            policy_id=item_in.policy_id,
            insurer_id=insurer_id,
            product_id=product_id,
            owner_id=item_in.owner_id or actor.id,
            next_action=item_in.next_action.strip(),
            due_date=item_in.due_date,
            source_entity_type=item_in.source_entity_type,
            source_entity_id=item_in.source_entity_id,
            reassignment_history=[],
        )
        session.add(item)
        session.commit()
        session.refresh(item)
        return item

    @staticmethod
    def list_items(
        *,
        session: Session,
        owner_id: uuid.UUID | None = None,
        insurer_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
        category: WorkQueueCategory | None = None,
        status: WorkQueueStatus | None = None,
        due_from: date | None = None,
        due_to: date | None = None,
        skip: int = 0,
        limit: int = 200,
    ) -> tuple[list[WorkQueueItem], int]:
        stmt = select(WorkQueueItem).where(col(WorkQueueItem.deleted_at).is_(None))
        if owner_id:
            stmt = stmt.where(WorkQueueItem.owner_id == owner_id)
        if insurer_id:
            stmt = stmt.where(WorkQueueItem.insurer_id == insurer_id)
        if product_id:
            stmt = stmt.where(WorkQueueItem.product_id == product_id)
        if category:
            stmt = stmt.where(WorkQueueItem.category == category)
        if status:
            stmt = stmt.where(WorkQueueItem.status == status)
        if due_from:
            stmt = stmt.where(WorkQueueItem.due_date >= due_from)
        if due_to:
            stmt = stmt.where(WorkQueueItem.due_date <= due_to)

        all_rows = list(
            session.exec(stmt.order_by(WorkQueueItem.due_date)).all()  # type: ignore[arg-type]
        )
        return all_rows[skip : skip + limit], len(all_rows)

    @staticmethod
    def update_item(
        *,
        session: Session,
        item_id: uuid.UUID,
        item_in: WorkQueueItemUpdate,
        actor: User,
    ) -> WorkQueueItem:
        item = session.get(WorkQueueItem, item_id)
        if not item or item.deleted_at is not None:
            raise WorkQueueNotFoundError("Work queue item not found.")

        data = item_in.model_dump(exclude_unset=True)
        if "owner_id" in data and data["owner_id"] != item.owner_id:
            history = list(item.reassignment_history or [])
            history.append(
                {
                    "from_owner_id": str(item.owner_id) if item.owner_id else None,
                    "to_owner_id": str(data["owner_id"]) if data["owner_id"] else None,
                    "changed_by_id": str(actor.id),
                    "changed_at": get_datetime_utc().isoformat(),
                    "reason": data.get("reassignment_reason"),
                }
            )
            item.reassignment_history = history
            item.owner_id = data["owner_id"]
            session.add(
                Activity(
                    client_id=item.client_id,
                    policy_id=item.policy_id,
                    activity_type=ActivityType.SYSTEM,
                    body=(
                        f"Work queue item ({item.category.value}) reassigned to "
                        f"{data['owner_id']}. Next action: {item.next_action}"
                    ),
                    created_by_id=actor.id,
                )
            )

        if "next_action" in data and data["next_action"] is not None:
            cleaned = data["next_action"].strip()
            if not cleaned:
                raise WorkQueueValidationError("next_action cannot be empty.")
            item.next_action = cleaned
        if "due_date" in data and data["due_date"] is not None:
            item.due_date = data["due_date"]
        if "status" in data and data["status"] is not None:
            item.status = data["status"]
            if item.status == WorkQueueStatus.COMPLETED:
                item.completed_at = get_datetime_utc()
                item.completed_by_id = actor.id

        item.updated_at = get_datetime_utc()
        session.add(item)
        session.commit()
        session.refresh(item)
        return item

    @staticmethod
    def get_expiry_desk(
        *,
        session: Session,
        as_of: date | None = None,
        lead_days: int = 30,
        insurer_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
        include_non_renewable: bool = True,
    ) -> ExpiryDeskResponse:
        """Read-only expiry desk over authoritative PolicyTerm rows (never creates renewal cases)."""
        target = as_of or get_nairobi_today()
        policies = list(
            session.exec(
                select(Policy).where(
                    col(Policy.deleted_at).is_(None),
                    Policy.status == PolicyStatus.ACTIVE,
                )
            ).all()
        )
        entries: list[ExpiryDeskEntry] = []
        counts = {"overdue": 0, "0_30": 0, "31_60": 0, "61_90": 0, "beyond_90": 0}

        for pol in policies:
            product = session.get(Product, pol.product_id) if pol.product_id else None
            if product_id and pol.product_id != product_id:
                continue
            if insurer_id and (product is None or product.insurer_id != insurer_id):
                continue

            is_renewable = _is_policy_renewable(pol, product)
            if not include_non_renewable and not is_renewable:
                continue

            # Latest confirmed PolicyTerm for this policy
            terms = list(
                session.exec(
                    select(PolicyTerm)
                    .where(
                        PolicyTerm.policy_id == pol.id,
                        col(PolicyTerm.deleted_at).is_(None),
                        PolicyTerm.status == PolicyTermStatus.CONFIRMED,
                    )
                    .order_by(PolicyTerm.coverage_end.desc())  # type: ignore[attr-defined]
                ).all()
            )
            if not terms:
                continue
            latest_term = terms[0]
            days_until = (latest_term.coverage_end - target).days
            bucket = _classify_expiry_bucket(days_until, lead_days=lead_days)
            counts[bucket] = counts.get(bucket, 0) + 1

            client = session.get(Client, pol.client_id)
            insurer = (
                session.get(Insurer, product.insurer_id)
                if product and product.insurer_id
                else None
            )
            open_ren = session.exec(
                select(Renewal).where(
                    Renewal.policy_id == pol.id,
                    col(Renewal.deleted_at).is_(None),
                    Renewal.status.notin_(  # type: ignore[attr-defined]
                        [RenewalStatus.COMPLETED, RenewalStatus.CANCELLED]
                    ),
                )
            ).first()

            entries.append(
                ExpiryDeskEntry(
                    policy_id=pol.id,
                    policy_number=pol.policy_number,
                    term_id=latest_term.id,
                    client_id=pol.client_id,
                    client_name=client.name if client else "Unknown",
                    insurer_id=insurer.id if insurer else None,
                    insurer_name=insurer.name if insurer else None,
                    product_id=product.id if product else None,
                    product_name=product.name if product else None,
                    coverage_end=latest_term.coverage_end,
                    days_until_expiry=days_until,
                    bucket=bucket,
                    is_renewable=is_renewable,
                    suppress_routine_renewal_task=not is_renewable,
                    open_renewal_id=open_ren.id if open_ren else None,
                    open_renewal_status=(open_ren.status.value if open_ren else None),
                )
            )

        entries.sort(key=lambda e: e.days_until_expiry)
        return ExpiryDeskResponse(
            as_of=target,
            lead_days=lead_days,
            counts_by_bucket=counts,
            items=entries,
        )

    @staticmethod
    def generate_t6_renewal_performance(
        *,
        session: Session,
        period_start: date | None = None,
        period_end: date | None = None,
        insurer_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
    ) -> T6RenewalPerformanceResponse:
        """T6 Renewal Performance: eligible expiries, in-progress, renewed, and lost cases with reasons."""
        policies = list(
            session.exec(select(Policy).where(col(Policy.deleted_at).is_(None))).all()
        )
        rows: list[T6RenewalPerformanceRow] = []
        in_progress = renewed = lost = 0

        for pol in policies:
            product = session.get(Product, pol.product_id) if pol.product_id else None
            if product_id and pol.product_id != product_id:
                continue
            if insurer_id and (product is None or product.insurer_id != insurer_id):
                continue
            if not _is_policy_renewable(pol, product):
                continue

            terms = list(
                session.exec(
                    select(PolicyTerm)
                    .where(
                        PolicyTerm.policy_id == pol.id,
                        col(PolicyTerm.deleted_at).is_(None),
                        PolicyTerm.status == PolicyTermStatus.CONFIRMED,
                    )
                    .order_by(PolicyTerm.coverage_end)  # type: ignore[arg-type]
                ).all()
            )
            if not terms:
                continue
            matching_terms = [
                t
                for t in terms
                if (period_start is None or t.coverage_end >= period_start)
                and (period_end is None or t.coverage_end <= period_end)
            ]
            if not matching_terms:
                continue
            exp_term = (
                matching_terms[-1]
                if (period_start is None and period_end is None)
                else matching_terms[0]
            )

            client = session.get(Client, pol.client_id)
            insurer = (
                session.get(Insurer, product.insurer_id)
                if product and product.insurer_id
                else None
            )
            latest_ren = session.exec(
                select(Renewal)
                .where(
                    Renewal.policy_id == pol.id,
                    col(Renewal.deleted_at).is_(None),
                )
                .order_by(Renewal.created_at.desc())  # type: ignore[attr-defined]
            ).first()

            outcome = "eligible_unstarted"
            loss_reason: str | None = None
            if latest_ren is not None:
                if latest_ren.status == RenewalStatus.COMPLETED:
                    outcome = "renewed"
                    renewed += 1
                elif latest_ren.status == RenewalStatus.CANCELLED:
                    outcome = "lost"
                    lost += 1
                    loss_reason = latest_ren.notes
                else:
                    outcome = "in_progress"
                    in_progress += 1

            rows.append(
                T6RenewalPerformanceRow(
                    policy_id=pol.id,
                    policy_number=pol.policy_number,
                    client_id=pol.client_id,
                    client_name=client.name if client else "Unknown",
                    insurer_name=insurer.name if insurer else None,
                    product_name=product.name if product else None,
                    expiry_date=exp_term.coverage_end,
                    outcome=outcome,
                    renewal_id=latest_ren.id if latest_ren else None,
                    loss_reason=loss_reason,
                )
            )

        return T6RenewalPerformanceResponse(
            period_start=period_start,
            period_end=period_end,
            eligible_expiries=len(rows),
            in_progress_count=in_progress,
            renewed_count=renewed,
            lost_count=lost,
            rows=rows,
        )

    @staticmethod
    def t6_to_csv(report: T6RenewalPerformanceResponse) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Policy Number",
                "Client",
                "Insurer",
                "Product",
                "Expiry Date",
                "Outcome",
                "Loss Reason",
            ]
        )
        for r in report.rows:
            writer.writerow(
                [
                    r.policy_number,
                    r.client_name,
                    r.insurer_name or "",
                    r.product_name or "",
                    r.expiry_date.isoformat(),
                    r.outcome,
                    r.loss_reason or "",
                ]
            )
        return buf.getvalue()
