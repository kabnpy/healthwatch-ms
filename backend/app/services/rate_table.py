import uuid
from decimal import Decimal
from typing import Any, TypeVar, cast

from sqlalchemy import func
from sqlalchemy.orm import InstrumentedAttribute, selectinload
from sqlmodel import Session, SQLModel, col, select
from sqlmodel.sql.expression import SelectOfScalar

from app.models import (
    MedicalTier,
    MedicalTierCreate,
    RateBenefit,
    RateBenefitCreate,
    RateBracket,
    RateBracketCreate,
    RateTableStatus,
    RateTableVersion,
    RateTableVersionCreate,
    RateTableVersionUpdate,
)


class RateTableError(Exception):
    """Base domain error for RateTableVersion lifecycle operations."""


class RateTableNotFoundError(RateTableError):
    """Raised when a requested RateTableVersion does not exist or is deleted."""


class RateTableConflictError(RateTableError):
    """Raised when a RateTableVersion state transition or mutation is invalid."""


class RateTableValidationError(RateTableError, ValueError):
    """Raised when rate bracket bounds or schedule inputs are invalid."""


def _validate_brackets(brackets: list[RateBracket], *, check_gaps: bool) -> None:
    """Validate bracket bounds, reject overlaps, and optionally reject gaps."""
    for b in brackets:
        if b.min_value < Decimal("0"):
            raise RateTableValidationError("Bracket min_value cannot be negative.")
        if b.max_value is not None and b.max_value <= b.min_value:
            raise RateTableValidationError(
                "Bracket max_value must be strictly greater than min_value."
            )

    if len(brackets) < 2:
        return

    ordered = sorted(
        brackets,
        key=lambda b: (
            b.min_value,
            b.max_value if b.max_value is not None else Decimal("Infinity"),
        ),
    )
    for prev, curr in zip(ordered, ordered[1:], strict=False):
        if prev.max_value is None or curr.min_value < prev.max_value:
            raise RateTableConflictError(
                f"Overlapping rate brackets: [{prev.min_value}, {prev.max_value}) "
                f"and [{curr.min_value}, {curr.max_value})."
            )
        if check_gaps and curr.min_value > prev.max_value:
            raise RateTableConflictError(
                f"Gap between rate brackets: {prev.max_value} to {curr.min_value}."
            )


Child = TypeVar("Child", bound=SQLModel)


class RateTableService:
    """Domain service owning RateTableVersion lifecycle and status transitions."""

    _ALLOWED_STATUS_TRANSITIONS: dict[RateTableStatus, set[RateTableStatus]] = {
        RateTableStatus.DRAFT: {RateTableStatus.PUBLISHED},
        RateTableStatus.PUBLISHED: {RateTableStatus.RETIRED},
        RateTableStatus.RETIRED: set(),
    }

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_version(self, rate_table_in: RateTableVersionCreate) -> RateTableVersion:
        """Persist a new RateTableVersion atomically."""
        db_obj = RateTableVersion.model_validate(rate_table_in)
        self.session.add(db_obj)
        self.session.commit()
        self.session.refresh(db_obj)
        return db_obj

    def get_version(self, rate_table_id: uuid.UUID) -> RateTableVersion:
        """Fetch a non-deleted RateTableVersion with brackets, benefits, and tiers."""
        statement = (
            select(RateTableVersion)
            .where(
                RateTableVersion.id == rate_table_id,
                col(RateTableVersion.deleted_at).is_(None),
            )
            .options(
                selectinload(
                    cast(InstrumentedAttribute[Any], RateTableVersion.brackets)
                ),
                selectinload(
                    cast(InstrumentedAttribute[Any], RateTableVersion.benefits)
                ),
                selectinload(
                    cast(InstrumentedAttribute[Any], RateTableVersion.medical_tiers)
                ),
            )
        )
        db_rate_table = self.session.exec(statement).first()
        if db_rate_table is None:
            raise RateTableNotFoundError("Rate table version not found")
        return db_rate_table

    def _base_query(
        self,
        *,
        insurer_id: uuid.UUID | None = None,
        class_of_insurance: str | None = None,
        status: RateTableStatus | None = None,
    ) -> SelectOfScalar[RateTableVersion]:
        statement = select(RateTableVersion).where(
            col(RateTableVersion.deleted_at).is_(None)
        )
        if insurer_id is not None:
            statement = statement.where(RateTableVersion.insurer_id == insurer_id)
        if class_of_insurance is not None:
            statement = statement.where(
                RateTableVersion.class_of_insurance == class_of_insurance
            )
        if status is not None:
            statement = statement.where(RateTableVersion.status == status)
        return statement

    def list_versions(
        self,
        *,
        skip: int = 0,
        limit: int = 100,
        insurer_id: uuid.UUID | None = None,
        class_of_insurance: str | None = None,
        status: RateTableStatus | None = None,
    ) -> tuple[list[RateTableVersion], int]:
        """List non-deleted RateTableVersions with optional filters and total count."""
        base_stmt = self._base_query(
            insurer_id=insurer_id,
            class_of_insurance=class_of_insurance,
            status=status,
        )
        items_stmt = (
            base_stmt.options(
                selectinload(
                    cast(InstrumentedAttribute[Any], RateTableVersion.brackets)
                ),
                selectinload(
                    cast(InstrumentedAttribute[Any], RateTableVersion.benefits)
                ),
                selectinload(
                    cast(InstrumentedAttribute[Any], RateTableVersion.medical_tiers)
                ),
            )
            .order_by(col(RateTableVersion.version_number).desc())
            .offset(skip)
            .limit(limit)
        )
        count_stmt = select(func.count()).select_from(base_stmt.subquery())
        items = list(self.session.exec(items_stmt).all())
        count = self.session.exec(count_stmt).one()
        return items, count

    def update_version(
        self,
        rate_table_id: uuid.UUID,
        rate_table_in: RateTableVersionUpdate,
    ) -> RateTableVersion:
        """Update draft metadata or transition RateTableVersion status atomically."""
        db_rate_table = self.get_version(rate_table_id)
        update_data = rate_table_in.model_dump(exclude_unset=True)

        new_status = update_data.get("status")
        if new_status is not None and new_status != db_rate_table.status:
            allowed = self._ALLOWED_STATUS_TRANSITIONS.get(db_rate_table.status, set())
            if new_status not in allowed:
                raise RateTableConflictError(
                    f"Invalid status transition from '{db_rate_table.status.value}' "
                    f"to '{new_status.value}'."
                )
            if (
                new_status == RateTableStatus.PUBLISHED
                and db_rate_table.brackets
                and db_rate_table.pricing_method.value == "bracketed_percentage"
            ):
                _validate_brackets(list(db_rate_table.brackets), check_gaps=True)

        non_status_fields = {k for k in update_data if k != "status"}
        if non_status_fields and db_rate_table.status != RateTableStatus.DRAFT:
            raise RateTableConflictError(
                f"Rate table version in '{db_rate_table.status.value}' status "
                "cannot be edited; only 'draft' versions are mutable."
            )

        db_rate_table.sqlmodel_update(update_data)
        self.session.add(db_rate_table)
        self.session.commit()
        self.session.refresh(db_rate_table)
        return db_rate_table

    def _require_draft_version(self, rate_table_id: uuid.UUID) -> RateTableVersion:
        db_rate_table = self.get_version(rate_table_id)
        if db_rate_table.status != RateTableStatus.DRAFT:
            raise RateTableConflictError(
                f"Rate table version in '{db_rate_table.status.value}' status "
                "cannot be modified; only 'draft' versions are mutable."
            )
        return db_rate_table

    def _add_child(
        self, rate_table_id: uuid.UUID, model_cls: type[Child], child_in: SQLModel
    ) -> Child:
        self._require_draft_version(rate_table_id)
        payload = child_in.model_copy(update={"rate_table_version_id": rate_table_id})
        db_obj = model_cls.model_validate(payload)
        self.session.add(db_obj)
        self.session.commit()
        self.session.refresh(db_obj)
        return db_obj

    def add_bracket(
        self, rate_table_id: uuid.UUID, bracket_in: RateBracketCreate
    ) -> RateBracket:
        """Add a RateBracket to a draft RateTableVersion atomically."""
        db_rate_table = self._require_draft_version(rate_table_id)
        candidate = RateBracket.model_validate(
            bracket_in.model_copy(update={"rate_table_version_id": rate_table_id})
        )
        _validate_brackets([*db_rate_table.brackets, candidate], check_gaps=False)
        self.session.add(candidate)
        self.session.commit()
        self.session.refresh(candidate)
        return candidate

    def add_benefit(
        self, rate_table_id: uuid.UUID, benefit_in: RateBenefitCreate
    ) -> RateBenefit:
        """Add a RateBenefit to a draft RateTableVersion atomically."""
        return self._add_child(rate_table_id, RateBenefit, benefit_in)

    def add_medical_tier(
        self, rate_table_id: uuid.UUID, tier_in: MedicalTierCreate
    ) -> MedicalTier:
        """Add a MedicalTier to a draft RateTableVersion atomically."""
        return self._add_child(rate_table_id, MedicalTier, tier_in)
