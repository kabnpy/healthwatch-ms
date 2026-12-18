import csv
import io
import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pydantic import BaseModel, Field
from sqlmodel import Session, func, select

from app.models import (
    Claim,
    ClaimCreate,
    ClaimStatus,
    ClaimUpdate,
    Client,
    Insurer,
    Policy,
    Product,
    RiskNote,
    User,
    UserRole,
    WorkQueueCategory,
    WorkQueueItem,
    WorkQueueStatus,
    get_datetime_utc,
)
from app.services.agency_profile import AgencyProfileService
from app.services.policy_term import PolicyTermService


class ClaimError(Exception):
    """Base domain error for Claim operations."""


class ClaimNotFoundError(ClaimError):
    """Raised when a requested Claim does not exist or is soft-deleted."""


class ClaimValidationError(ClaimError, ValueError):
    """Raised when a Claim invariant or status transition fails."""


class ClaimAccessDeniedError(PermissionError):
    """Raised when a user lacks medical access permission to view a medical claim."""


class T8ClaimsRegisterRow(BaseModel):
    claim_id: uuid.UUID
    claim_number: str
    carrier_reference: str | None = None
    policy_id: uuid.UUID
    policy_number: str
    policy_term_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    client_name: str | None = None
    insurer_name: str | None = None
    date_of_loss: date
    date_reported: date
    status: str
    owner_id: uuid.UUID | None = None
    next_action: str | None = None
    followup_date: date | None = None
    settled_amount: Decimal | None = None
    closure_outcome: str | None = None


class T8ClaimsRegisterResponse(BaseModel):
    total_count: int
    rows: list[T8ClaimsRegisterRow] = Field(default_factory=list)


class ClaimService:
    ALLOWED_TRANSITIONS: dict[ClaimStatus, set[ClaimStatus]] = {
        ClaimStatus.INTIMATED: {
            ClaimStatus.DOCUMENTS_PENDING,
            ClaimStatus.ADJUSTER_APPOINTED,
            ClaimStatus.DECLINED,
            ClaimStatus.CLOSED,
        },
        ClaimStatus.DOCUMENTS_PENDING: {
            ClaimStatus.ADJUSTER_APPOINTED,
            ClaimStatus.REPAIRS_AUTHORIZED,
            ClaimStatus.DISCHARGE_VOUCHER,
            ClaimStatus.DECLINED,
            ClaimStatus.CLOSED,
        },
        ClaimStatus.ADJUSTER_APPOINTED: {
            ClaimStatus.REPAIRS_AUTHORIZED,
            ClaimStatus.DISCHARGE_VOUCHER,
            ClaimStatus.SETTLED,
            ClaimStatus.DECLINED,
            ClaimStatus.CLOSED,
        },
        ClaimStatus.REPAIRS_AUTHORIZED: {
            ClaimStatus.DISCHARGE_VOUCHER,
            ClaimStatus.SETTLED,
            ClaimStatus.CLOSED,
        },
        ClaimStatus.DISCHARGE_VOUCHER: {
            ClaimStatus.SETTLED,
            ClaimStatus.CLOSED,
        },
        ClaimStatus.SETTLED: {
            ClaimStatus.CLOSED,
        },
        ClaimStatus.DECLINED: {
            ClaimStatus.CLOSED,
        },
        ClaimStatus.CLOSED: set(),
    }

    @staticmethod
    def is_medical_claim(*, session: Session, claim: Claim) -> bool:
        policy = session.get(Policy, claim.policy_id)
        if policy is None or policy.product_id is None:
            return False
        product = session.get(Product, policy.product_id)
        return (
            product is not None
            and "medical" in (product.class_of_insurance or "").lower()
        )

    @classmethod
    def check_user_can_access_claim(
        cls, *, session: Session, user: User | None, claim: Claim
    ) -> None:
        if user is None or user.is_superuser or user.role == UserRole.ADMIN:
            return
        if (
            cls.is_medical_claim(session=session, claim=claim)
            and not user.can_access_medical
        ):
            AgencyProfileService.record_audit_event(
                session=session,
                event_type="sensitive_medical_claim_denied",
                actor=user,
                target_type="Claim",
                target_id=str(claim.id),
                details={"policy_id": str(claim.policy_id)},
            )
            raise ClaimAccessDeniedError(
                "User lacks medical record permission to view this claim."
            )

    @classmethod
    def get_claim(
        cls, *, session: Session, claim_id: uuid.UUID, user: User | None = None
    ) -> Claim:
        claim = session.exec(
            select(Claim).where(
                Claim.id == claim_id,
                Claim.deleted_at.is_(None),  # type: ignore[union-attr]
            )
        ).first()
        if not claim:
            raise ClaimNotFoundError("Claim not found")
        cls.check_user_can_access_claim(session=session, user=user, claim=claim)
        return claim

    @classmethod
    def list_claims(
        cls,
        *,
        session: Session,
        skip: int = 0,
        limit: int = 100,
        policy_id: uuid.UUID | None = None,
        client_id: uuid.UUID | None = None,
        user: User | None = None,
    ) -> tuple[list[Claim], int]:
        statement = select(Claim).where(Claim.deleted_at.is_(None))  # type: ignore[union-attr]
        if policy_id:
            statement = statement.where(Claim.policy_id == policy_id)
        if client_id:
            statement = statement.join(Policy).where(Policy.client_id == client_id)

        if (
            user is None
            or user.is_superuser
            or user.role == UserRole.ADMIN
            or user.can_access_medical
        ):
            count_statement = select(func.count()).select_from(statement.subquery())
            count = session.exec(count_statement).one()
            claims = list(session.exec(statement.offset(skip).limit(limit)).all())
            return claims, count

        all_claims = list(session.exec(statement).all())
        visible = [
            c for c in all_claims if not cls.is_medical_claim(session=session, claim=c)
        ]
        return visible[skip : skip + limit], len(visible)

    @staticmethod
    def create_claim(
        *, session: Session, claim_in: ClaimCreate, actor: User | None = None
    ) -> Claim:
        db_obj = Claim.model_validate(claim_in)
        policy = session.get(Policy, db_obj.policy_id)
        if policy is not None:
            if db_obj.client_id is None:
                db_obj.client_id = policy.client_id
            if db_obj.policy_term_id is None:
                eff = PolicyTermService.get_effective_cover(
                    session=session, policy_id=policy.id, as_of=db_obj.date_of_loss
                )
                if eff.active_term is not None:
                    db_obj.policy_term_id = eff.active_term.id
        if db_obj.owner_id is None and actor is not None:
            db_obj.owner_id = actor.id

        session.add(db_obj)
        session.flush()

        if db_obj.followup_date is not None and db_obj.client_id is not None:
            session.add(
                WorkQueueItem(
                    category=WorkQueueCategory.CLAIM,
                    status=WorkQueueStatus.OPEN,
                    client_id=db_obj.client_id,
                    policy_id=db_obj.policy_id,
                    owner_id=db_obj.owner_id or (actor.id if actor else None),
                    next_action=db_obj.next_action
                    or f"Follow up on claim {db_obj.claim_number}",
                    due_date=db_obj.followup_date,
                    source_entity_type="Claim",
                    source_entity_id=db_obj.id,
                    reassignment_history=[],
                )
            )
        session.commit()
        session.refresh(db_obj)
        return db_obj

    @classmethod
    def generate_t8_claims_register(
        cls,
        *,
        session: Session,
        user: User,
        policy_id: uuid.UUID | None = None,
        status: ClaimStatus | None = None,
        owner_id: uuid.UUID | None = None,
    ) -> T8ClaimsRegisterResponse:
        claims, _ = cls.list_claims(
            session=session,
            skip=0,
            limit=1000,
            policy_id=policy_id,
            user=user,
        )
        rows: list[T8ClaimsRegisterRow] = []
        for c in claims:
            if status and c.status != status:
                continue
            if owner_id and c.owner_id != owner_id:
                continue
            pol = session.get(Policy, c.policy_id)
            cl = session.get(Client, c.client_id) if c.client_id else None
            prod = (
                session.get(Product, pol.product_id)
                if (pol and pol.product_id)
                else None
            )
            ins = (
                session.get(Insurer, prod.insurer_id)
                if (prod and prod.insurer_id)
                else None
            )
            rows.append(
                T8ClaimsRegisterRow(
                    claim_id=c.id,
                    claim_number=c.claim_number,
                    carrier_reference=c.carrier_reference,
                    policy_id=c.policy_id,
                    policy_number=pol.policy_number if pol else "Unknown",
                    policy_term_id=c.policy_term_id,
                    client_id=c.client_id,
                    client_name=cl.name if cl else None,
                    insurer_name=ins.name if ins else None,
                    date_of_loss=c.date_of_loss,
                    date_reported=c.date_reported,
                    status=c.status.value,
                    owner_id=c.owner_id,
                    next_action=c.next_action,
                    followup_date=c.followup_date,
                    settled_amount=c.settled_amount,
                    closure_outcome=c.closure_outcome,
                )
            )
        return T8ClaimsRegisterResponse(total_count=len(rows), rows=rows)

    @staticmethod
    def t8_to_csv(report: T8ClaimsRegisterResponse) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(
            [
                "Claim Number",
                "Carrier Ref",
                "Policy Number",
                "Term ID",
                "Client",
                "Insurer",
                "Loss Date",
                "Status",
                "Settled Amount (KES)",
                "Closure Outcome",
            ]
        )
        for r in report.rows:
            w.writerow(
                [
                    r.claim_number,
                    r.carrier_reference or "",
                    r.policy_number,
                    str(r.policy_term_id) if r.policy_term_id else "",
                    r.client_name or "",
                    r.insurer_name or "",
                    r.date_of_loss.isoformat(),
                    r.status,
                    str(r.settled_amount) if r.settled_amount is not None else "",
                    r.closure_outcome or "",
                ]
            )
        return buf.getvalue()

    @staticmethod
    def update_claim(
        *,
        session: Session,
        claim_id: uuid.UUID,
        claim_in: ClaimUpdate,
        user: User | None = None,
    ) -> Claim:
        db_claim = ClaimService.get_claim(
            session=session, claim_id=claim_id, user=user
        )
        if claim_in.status is not None and claim_in.status != db_claim.status:
            if not ClaimService.validate_transition(db_claim.status, claim_in.status):
                raise ClaimValidationError(
                    f"Invalid claim status transition from {db_claim.status.value} to {claim_in.status.value}"
                )

        claim_data = claim_in.model_dump(exclude_unset=True)
        db_claim.sqlmodel_update(claim_data)
        session.add(db_claim)
        session.commit()
        session.refresh(db_claim)
        return db_claim

    @staticmethod
    def delete_claim(
        *, session: Session, claim_id: uuid.UUID, user: User | None = None
    ) -> None:
        db_claim = ClaimService.get_claim(
            session=session, claim_id=claim_id, user=user
        )
        db_claim.deleted_at = get_datetime_utc()
        session.add(db_claim)
        session.commit()

    @staticmethod
    def validate_transition(
        current_status: ClaimStatus, target_status: ClaimStatus
    ) -> bool:
        if current_status == target_status:
            return True
        allowed = ClaimService.ALLOWED_TRANSITIONS.get(current_status, set())
        return target_status in allowed

    @staticmethod
    def calculate_policy_loss_ratio(
        session: Session, policy_id: uuid.UUID, *, user: User | None = None
    ) -> dict[str, Any]:
        """
        Calculates historical loss ratio and advocacy metrics for renewal negotiations.
        Loss Ratio = (Total Settled + Open Estimated Reserves) / Total Net Earned Premium
        """
        if user is not None and not user.is_superuser and user.role != UserRole.ADMIN:
            policy = session.get(Policy, policy_id)
            product = (
                session.get(Product, policy.product_id)
                if policy and policy.product_id
                else None
            )
            if (
                product is not None
                and "medical" in (product.class_of_insurance or "").lower()
                and not user.can_access_medical
            ):
                AgencyProfileService.record_audit_event(
                    session=session,
                    event_type="sensitive_medical_claim_denied",
                    actor=user,
                    target_type="Policy",
                    target_id=str(policy_id),
                    details={"action": "advocacy_summary"},
                )
                raise ClaimAccessDeniedError(
                    "User lacks medical record permission to view medical claim history."
                )
        # 1. Total Net Premium from active, non-deleted ISSUED risk notes
        from app.models import RiskNoteStatus

        risk_notes = session.exec(
            select(RiskNote).where(
                RiskNote.policy_id == policy_id,
                RiskNote.deleted_at.is_(None),  # type: ignore[union-attr]
                RiskNote.status == RiskNoteStatus.ISSUED,
            )
        ).all()
        total_earned_premium = sum(
            (rn.net_premium for rn in risk_notes if rn.net_premium),
            Decimal("0.00"),
        )

        # 2. Claims aggregation
        claims = session.exec(
            select(Claim).where(
                Claim.policy_id == policy_id,
                Claim.deleted_at.is_(None),  # type: ignore[union-attr]
            )
        ).all()

        total_settled = Decimal("0.00")
        total_open_reserves = Decimal("0.00")
        closed_or_declined_count = 0
        active_claims_count = 0

        for c in claims:
            if c.status == ClaimStatus.SETTLED:
                total_settled += c.settled_amount or Decimal("0.00")
            elif c.status in (ClaimStatus.DECLINED, ClaimStatus.CLOSED):
                closed_or_declined_count += 1
            else:
                active_claims_count += 1
                total_open_reserves += c.reserve_amount or Decimal("0.00")

        total_incurred_claims = total_settled + total_open_reserves

        if total_earned_premium > 0:
            loss_ratio_percent = (
                (total_incurred_claims / total_earned_premium) * Decimal("100.00")
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            loss_ratio_percent = Decimal("0.00")

        # Advocacy assessment
        if loss_ratio_percent <= Decimal("40.00"):
            advocacy_rating = "EXCELLENT"
            advocacy_note = (
                "Strong candidate for renewal discount and carrier concessions."
            )
        elif loss_ratio_percent <= Decimal("65.00"):
            advocacy_rating = "GOOD"
            advocacy_note = (
                "Standard renewal rates; protect existing commission and terms."
            )
        else:
            advocacy_rating = "HIGH_RISK"
            advocacy_note = "High loss ratio; anticipate carrier loaded rates or deductible revisions."

        return {
            "policy_id": str(policy_id),
            "total_earned_premium": str(total_earned_premium),
            "total_settled": str(total_settled),
            "total_open_reserves": str(total_open_reserves),
            "total_incurred_claims": str(total_incurred_claims),
            "loss_ratio_percent": str(loss_ratio_percent),
            "claims_count": len(claims),
            "active_claims_count": active_claims_count,
            "closed_or_declined_count": closed_or_declined_count,
            "advocacy_rating": advocacy_rating,
            "advocacy_note": advocacy_note,
        }


ClaimAdvocacyService = ClaimService
