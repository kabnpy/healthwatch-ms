"""Phase 3 service: authoritative PolicyTerm lifecycle, takeover, carrier switch, backfill, and T2 policy register."""

import csv
import io
import uuid
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from app.models import (
    Activity,
    ActivityType,
    Client,
    Document,
    Insurer,
    Invoice,
    InvoiceLineItem,
    Policy,
    PolicyStatus,
    PolicyTerm,
    PolicyTermPublic,
    PolicyTermStatus,
    Product,
    Renewal,
    RenewalStatus,
    RiskNote,
    RiskNoteStatus,
    TermEndorsement,
    TransactionType,
    User,
    UserRole,
    get_datetime_utc,
    get_nairobi_today,
)


class PolicyTermError(Exception):
    """Base domain error for PolicyTerm operations."""


class PolicyTermNotFoundError(PolicyTermError):
    """Raised when a Policy or PolicyTerm is not found."""


class PolicyTermValidationError(PolicyTermError):
    """Raised when dates, evidence, or lifecycle transitions are invalid."""


class PolicyTermConflictError(PolicyTermError):
    """Raised when a unique constraint or state conflict occurs."""


class PolicyTakeoverRequest(BaseModel):
    client_id: uuid.UUID
    product_id: uuid.UUID
    policy_number: str | None = None
    source_reference: str | None = None
    coverage_start: date
    coverage_end: date
    sum_insured: Decimal | None = None
    net_premium: Decimal | None = None
    total_premium: Decimal | None = None
    agreed_cover: dict[str, Any] = Field(default_factory=dict)
    evidence_document_id: uuid.UUID | None = None
    is_renewable: bool | None = None


class PolicyTermCancelRequest(BaseModel):
    effective_date: date
    scope: str
    reason: str
    authority: str


class PolicyTermReinstateRequest(BaseModel):
    reinstatement_date: date
    evidence_document_id: uuid.UUID
    reason: str | None = None


class PolicyNumberChangeRequest(BaseModel):
    new_policy_number: str
    reason: str | None = None


class CarrierSwitchRequest(BaseModel):
    new_product_id: uuid.UUID
    new_policy_number: str | None = None
    coverage_start: date
    coverage_end: date
    sum_insured: Decimal | None = None
    net_premium: Decimal | None = None
    total_premium: Decimal | None = None
    agreed_cover: dict[str, Any] = Field(default_factory=dict)
    evidence_document_id: uuid.UUID | None = None


class CoverageGapOrOverlap(BaseModel):
    kind: str  # gap | overlap
    start_date: date
    end_date: date
    term_ids: list[uuid.UUID]


class EffectiveCoverResponse(BaseModel):
    policy_id: uuid.UUID
    as_of: date
    is_covered: bool
    active_term: PolicyTermPublic | None = None
    future_terms: list[PolicyTermPublic] = Field(default_factory=list)
    anomalies: list[CoverageGapOrOverlap] = Field(default_factory=list)


class LegacyBackfillResult(BaseModel):
    dry_run: bool
    policies_scanned: int
    terms_created: int
    terms_existing: int
    ambiguous_queued: int
    overlaps_flagged: int
    ambiguous_policy_ids: list[uuid.UUID] = Field(default_factory=list)
    overlap_policy_ids: list[uuid.UUID] = Field(default_factory=list)


class T2PolicyRegisterRow(BaseModel):
    policy_id: uuid.UUID
    policy_number: str
    internal_reference: str | None = None
    client_id: uuid.UUID
    client_name: str
    insurer_id: uuid.UUID | None = None
    insurer_name: str | None = None
    product_id: uuid.UUID | None = None
    product_name: str | None = None
    insured_subject: str
    sum_insured: Decimal | None = None
    term_id: uuid.UUID | None = None
    coverage_start: date | None = None
    coverage_end: date | None = None
    status: str
    total_premium: Decimal | None = None
    premium_paid: Decimal | None = None
    payment_status: str  # paid | partial | unpaid | unknown


class T2PolicyRegisterResponse(BaseModel):
    as_of: date
    total_count: int
    rows: list[T2PolicyRegisterRow]


def _q2(val: Decimal | None) -> Decimal | None:
    if val is None:
        return None
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _is_term_effective_on(term: PolicyTerm, as_of: date) -> bool:
    if term.status not in (
        PolicyTermStatus.CONFIRMED,
        PolicyTermStatus.CANCELLED,
    ):
        return False
    if as_of < term.coverage_start or as_of > term.coverage_end:
        return False
    if term.cancelled_at is not None and as_of >= term.cancelled_at:
        if term.reinstated_from is not None and as_of >= term.reinstated_from:
            return True
        return False
    return True


def _detect_anomalies(terms: list[PolicyTerm]) -> list[CoverageGapOrOverlap]:
    """Detect gaps and overlaps across ordered confirmed/cancelled terms."""
    anomalies: list[CoverageGapOrOverlap] = []
    relevant = sorted(
        [
            t
            for t in terms
            if t.status in (PolicyTermStatus.CONFIRMED, PolicyTermStatus.CANCELLED)
        ],
        key=lambda t: (t.coverage_start, t.coverage_end),
    )
    # Check intra-term cancellation/reinstatement gaps
    for t in relevant:
        if (
            t.cancelled_at is not None
            and t.reinstated_from is not None
            and t.reinstated_from > t.cancelled_at
        ):
            anomalies.append(
                CoverageGapOrOverlap(
                    kind="gap",
                    start_date=t.cancelled_at,
                    end_date=t.reinstated_from - timedelta(days=1),
                    term_ids=[t.id],
                )
            )
    # Check inter-term gaps and overlaps
    for prev, curr in zip(relevant, relevant[1:], strict=False):
        prev_end = (
            prev.cancelled_at - timedelta(days=1)
            if prev.cancelled_at is not None and prev.reinstated_from is None
            else prev.coverage_end
        )
        if curr.coverage_start <= prev_end:
            anomalies.append(
                CoverageGapOrOverlap(
                    kind="overlap",
                    start_date=curr.coverage_start,
                    end_date=min(prev_end, curr.coverage_end),
                    term_ids=[prev.id, curr.id],
                )
            )
        elif curr.coverage_start > prev_end + timedelta(days=1):
            anomalies.append(
                CoverageGapOrOverlap(
                    kind="gap",
                    start_date=prev_end + timedelta(days=1),
                    end_date=curr.coverage_start - timedelta(days=1),
                    term_ids=[prev.id, curr.id],
                )
            )
    return anomalies


class PolicyTermService:
    """Owns authoritative PolicyTerm records, effective-date resolution, takeovers, and T2 register."""

    @staticmethod
    def _next_term_number(session: Session, policy_id: uuid.UUID) -> int:
        existing = list(
            session.exec(
                select(PolicyTerm.term_number).where(
                    PolicyTerm.policy_id == policy_id,
                    col(PolicyTerm.deleted_at).is_(None),
                )
            ).all()
        )
        return (max(existing) + 1) if existing else 1

    @classmethod
    def register_term(
        cls,
        *,
        session: Session,
        policy_id: uuid.UUID,
        coverage_start: date,
        coverage_end: date,
        sum_insured: Decimal | None = None,
        net_premium: Decimal | None = None,
        total_premium: Decimal | None = None,
        agreed_cover: dict[str, Any] | None = None,
        source_type: str = "placement",
        source_reference: str | None = None,
        risk_note_id: uuid.UUID | None = None,
        evidence_document_id: uuid.UUID | None = None,
        status: PolicyTermStatus = PolicyTermStatus.CONFIRMED,
        actor: User | None = None,
        predecessor_term_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> PolicyTerm:
        if coverage_end < coverage_start:
            raise PolicyTermValidationError(
                "coverage_end cannot be earlier than coverage_start."
            )
        policy = session.get(Policy, policy_id)
        if not policy or policy.deleted_at is not None:
            raise PolicyTermNotFoundError("Policy not found.")

        if source_reference:
            existing = session.exec(
                select(PolicyTerm).where(
                    PolicyTerm.policy_id == policy_id,
                    PolicyTerm.source_reference == source_reference,
                    col(PolicyTerm.deleted_at).is_(None),
                )
            ).first()
            if existing is not None:
                return existing

        term = PolicyTerm(
            policy_id=policy_id,
            term_number=cls._next_term_number(session, policy_id),
            status=status,
            coverage_start=coverage_start,
            coverage_end=coverage_end,
            sum_insured=_q2(sum_insured),
            net_premium=_q2(net_premium),
            total_premium=_q2(total_premium),
            agreed_cover=agreed_cover or {},
            source_type=source_type,
            source_reference=source_reference,
            risk_note_id=risk_note_id,
            evidence_document_id=evidence_document_id,
            confirmed_at=(
                get_datetime_utc() if status == PolicyTermStatus.CONFIRMED else None
            ),
            confirmed_by_id=(
                actor.id if actor and status == PolicyTermStatus.CONFIRMED else None
            ),
            predecessor_term_id=predecessor_term_id,
        )
        session.add(term)
        if commit:
            session.commit()
            session.refresh(term)
        else:
            session.flush()
        return term

    @classmethod
    def takeover_policy(
        cls,
        *,
        session: Session,
        req: PolicyTakeoverRequest,
        actor: User,
    ) -> tuple[Policy, PolicyTerm, bool]:
        """Idempotently register an existing carrier policy without issuing a duplicate invoice or Risk Note."""
        if req.coverage_end < req.coverage_start:
            raise PolicyTermValidationError(
                "coverage_end cannot be earlier than coverage_start."
            )
        client = session.get(Client, req.client_id)
        if not client or client.deleted_at is not None:
            raise PolicyTermNotFoundError("Client not found.")
        product = session.get(Product, req.product_id)
        if not product or product.deleted_at is not None:
            raise PolicyTermNotFoundError("Product not found.")

        # Idempotent check by source_reference or policy_number
        existing_policy: Policy | None = None
        if req.source_reference:
            existing_term = session.exec(
                select(PolicyTerm).where(
                    PolicyTerm.source_reference == req.source_reference,
                    col(PolicyTerm.deleted_at).is_(None),
                )
            ).first()
            if existing_term is not None:
                pol = session.get(Policy, existing_term.policy_id)
                if pol is not None:
                    if (
                        pol.client_id != req.client_id
                        or pol.product_id != req.product_id
                    ):
                        raise PolicyTermValidationError(
                            "Takeover source belongs to another portfolio."
                        )
                    return pol, existing_term, False

        if req.policy_number:
            existing_policy = session.exec(
                select(Policy).where(
                    Policy.policy_number == req.policy_number,
                    col(Policy.deleted_at).is_(None),
                )
            ).first()

        created = False
        if existing_policy is None:
            internal_ref = f"INT-{uuid.uuid4().hex[:10].upper()}"
            pol_number = req.policy_number or internal_ref
            existing_policy = Policy(
                policy_number=pol_number,
                internal_reference=internal_ref,
                client_id=req.client_id,
                product_id=req.product_id,
                status=PolicyStatus.ACTIVE,
                inception_date=req.coverage_start,
                is_renewable=req.is_renewable,
            )
            session.add(existing_policy)
            session.flush()
            created = True

        if (
            existing_policy.client_id != req.client_id
            or existing_policy.product_id != req.product_id
        ):
            raise PolicyTermValidationError(
                "Policy number belongs to another portfolio."
            )
        # Check if same period already exists on this policy
        dup_term = session.exec(
            select(PolicyTerm).where(
                PolicyTerm.policy_id == existing_policy.id,
                PolicyTerm.coverage_start == req.coverage_start,
                PolicyTerm.coverage_end == req.coverage_end,
                col(PolicyTerm.deleted_at).is_(None),
            )
        ).first()
        if dup_term is not None:
            return existing_policy, dup_term, False

        term = cls.register_term(
            session=session,
            policy_id=existing_policy.id,
            coverage_start=req.coverage_start,
            coverage_end=req.coverage_end,
            sum_insured=req.sum_insured,
            net_premium=req.net_premium,
            total_premium=req.total_premium,
            agreed_cover=req.agreed_cover,
            source_type="takeover",
            source_reference=req.source_reference,
            evidence_document_id=req.evidence_document_id,
            status=PolicyTermStatus.CONFIRMED,
            actor=actor,
            commit=False,
        )

        if req.evidence_document_id is None:
            session.add(
                Activity(
                    client_id=req.client_id,
                    policy_id=existing_policy.id,
                    activity_type=ActivityType.REMINDER,
                    body=(
                        f"Missing takeover evidence for policy {existing_policy.policy_number} "
                        f"({req.coverage_start} to {req.coverage_end})."
                    ),
                    created_by_id=actor.id,
                )
            )

        session.commit()
        session.refresh(existing_policy)
        session.refresh(term)
        return existing_policy, term, created

    @staticmethod
    def list_terms(*, session: Session, policy_id: uuid.UUID) -> list[PolicyTerm]:
        return list(
            session.exec(
                select(PolicyTerm)
                .where(
                    PolicyTerm.policy_id == policy_id,
                    col(PolicyTerm.deleted_at).is_(None),
                )
                .order_by(PolicyTerm.coverage_start, PolicyTerm.term_number)  # type: ignore[arg-type]
            ).all()
        )

    @staticmethod
    def endorsement_target(
        session: Session, policy_id: uuid.UUID, effective: date
    ) -> PolicyTerm:
        from app.services.policy import PolicyValidationError

        terms = session.exec(
            select(PolicyTerm)
            .where(
                PolicyTerm.policy_id == policy_id,
                col(PolicyTerm.deleted_at).is_(None),
                PolicyTerm.coverage_start <= effective,
                PolicyTerm.coverage_end >= effective,
            )
            .with_for_update()
        ).all()
        matches = [term for term in terms if _is_term_effective_on(term, effective)]
        if len(matches) != 1:
            raise PolicyValidationError(
                "Endorsement requires exactly one effective term."
            )
        term = matches[0]
        later = session.exec(
            select(TermEndorsement).where(
                TermEndorsement.term_id == term.id,
                TermEndorsement.effective_date > effective,
            )
        ).first()
        if later:
            raise PolicyValidationError(
                "Review later endorsements before backdating a change."
            )
        return term

    @staticmethod
    def _project_term(
        session: Session, term: PolicyTerm, as_of: date
    ) -> PolicyTermPublic:
        result = PolicyTermPublic.model_validate(term.model_dump())
        changes = session.exec(
            select(TermEndorsement)
            .where(
                TermEndorsement.term_id == term.id,
                TermEndorsement.effective_date <= as_of,
            )
            .order_by(
                col(TermEndorsement.effective_date), col(TermEndorsement.recorded_at)
            )
        ).all()
        for change in changes:
            result.agreed_cover = change.cover
            result.risk_note_id = change.risk_note_id
            value = change.cover.get(
                "sum_insured", (change.cover.get("vehicle") or {}).get("sum_insured")
            )
            if value is not None:
                result.sum_insured = _q2(Decimal(str(value)))
            if result.total_premium is not None:
                result.total_premium += change.total_delta
            if result.net_premium is not None:
                result.net_premium += change.net_delta
        return result

    @classmethod
    def get_effective_cover(
        cls,
        *,
        session: Session,
        policy_id: uuid.UUID,
        as_of: date,
    ) -> EffectiveCoverResponse:
        policy = session.get(Policy, policy_id)
        if not policy or policy.deleted_at is not None:
            raise PolicyTermNotFoundError("Policy not found.")

        terms = cls.list_terms(session=session, policy_id=policy_id)
        active: PolicyTerm | None = None
        future: list[PolicyTermPublic] = []

        for t in terms:
            if _is_term_effective_on(t, as_of):
                active = t
            elif t.status == PolicyTermStatus.CONFIRMED and t.coverage_start > as_of:
                future.append(PolicyTermPublic.model_validate(t.model_dump()))

        anomalies = _detect_anomalies(terms)
        return EffectiveCoverResponse(
            policy_id=policy_id,
            as_of=as_of,
            is_covered=active is not None,
            active_term=(cls._project_term(session, active, as_of) if active else None),
            future_terms=future,
            anomalies=anomalies,
        )

    @staticmethod
    def cancel_term(
        *,
        session: Session,
        policy_id: uuid.UUID,
        term_id: uuid.UUID,
        req: PolicyTermCancelRequest,
        actor: User,
    ) -> PolicyTerm:
        """Cancel a term without generating a Risk Note, preserving prior coverage."""
        term = session.get(PolicyTerm, term_id)
        if not term or term.policy_id != policy_id or term.deleted_at is not None:
            raise PolicyTermNotFoundError("Policy term not found.")
        if not req.reason.strip() or not req.authority.strip() or not req.scope.strip():
            raise PolicyTermValidationError(
                "Cancellation requires scope, reason, and authority."
            )
        if (
            req.effective_date < term.coverage_start
            or req.effective_date > term.coverage_end
        ):
            raise PolicyTermValidationError(
                "Cancellation effective_date must fall within the term coverage period."
            )
        term.status = PolicyTermStatus.CANCELLED
        term.cancelled_at = req.effective_date
        term.cancellation_scope = req.scope.strip()
        term.cancellation_reason = req.reason.strip()
        term.cancellation_authority = req.authority.strip()
        term.updated_at = get_datetime_utc()

        policy = session.get(Policy, policy_id)
        if policy is not None:
            session.add(
                Activity(
                    client_id=policy.client_id,
                    policy_id=policy.id,
                    activity_type=ActivityType.SYSTEM,
                    body=(
                        f"Term #{term.term_number} cancelled effective {req.effective_date} "
                        f"(scope: {req.scope}, authority: {req.authority}). Reason: {req.reason}"
                    ),
                    created_by_id=actor.id,
                )
            )
        session.add(term)
        session.commit()
        session.refresh(term)
        return term

    @staticmethod
    def reinstate_term(
        *,
        session: Session,
        policy_id: uuid.UUID,
        term_id: uuid.UUID,
        req: PolicyTermReinstateRequest,
        actor: User,
    ) -> PolicyTerm:
        """Reinstate a cancelled term with explicit evidence, preserving the uninsured gap."""
        term = session.get(PolicyTerm, term_id)
        if not term or term.policy_id != policy_id or term.deleted_at is not None:
            raise PolicyTermNotFoundError("Policy term not found.")
        if term.cancelled_at is None:
            raise PolicyTermValidationError("Only a cancelled term can be reinstated.")
        if session.get(Document, req.evidence_document_id) is None:
            raise PolicyTermNotFoundError("Reinstatement evidence document not found.")
        if (
            req.reinstatement_date < term.cancelled_at
            or req.reinstatement_date > term.coverage_end
        ):
            raise PolicyTermValidationError(
                "reinstatement_date must be on or after cancelled_at and within the term."
            )

        term.status = PolicyTermStatus.CONFIRMED
        term.reinstated_from = req.reinstatement_date
        term.reinstatement_evidence_id = req.evidence_document_id
        term.updated_at = get_datetime_utc()

        policy = session.get(Policy, policy_id)
        if policy is not None:
            session.add(
                Activity(
                    client_id=policy.client_id,
                    policy_id=policy.id,
                    activity_type=ActivityType.SYSTEM,
                    body=(
                        f"Term #{term.term_number} reinstated from {req.reinstatement_date} "
                        f"(gap preserved from {term.cancelled_at})."
                    ),
                    created_by_id=actor.id,
                )
            )
        session.add(term)
        session.commit()
        session.refresh(term)
        return term

    @staticmethod
    def change_policy_number(
        *,
        session: Session,
        policy_id: uuid.UUID,
        req: PolicyNumberChangeRequest,
        actor: User,
    ) -> Policy:
        policy = session.get(Policy, policy_id)
        if not policy or policy.deleted_at is not None:
            raise PolicyTermNotFoundError("Policy not found.")
        new_num = req.new_policy_number.strip()
        if not new_num:
            raise PolicyTermValidationError("new_policy_number cannot be empty.")
        existing = session.exec(
            select(Policy).where(
                Policy.policy_number == new_num,
                Policy.id != policy_id,
                col(Policy.deleted_at).is_(None),
            )
        ).first()
        if existing is not None:
            raise PolicyTermConflictError("That policy number is already in use.")

        history = list(policy.policy_number_history or [])
        history.append(
            {
                "previous_number": policy.policy_number,
                "new_number": new_num,
                "changed_at": get_datetime_utc().isoformat(),
                "changed_by_id": str(actor.id),
                "reason": req.reason,
            }
        )
        policy.policy_number = new_num
        policy.policy_number_history = history
        policy.updated_at = get_datetime_utc()
        session.add(policy)
        session.commit()
        session.refresh(policy)
        return policy

    @classmethod
    def carrier_switch(
        cls,
        *,
        session: Session,
        policy_id: uuid.UUID,
        req: CarrierSwitchRequest,
        actor: User,
    ) -> tuple[Policy, PolicyTerm]:
        """Open a linked successor policy under a new insurer/product."""
        old_policy = session.get(Policy, policy_id)
        if not old_policy or old_policy.deleted_at is not None:
            raise PolicyTermNotFoundError("Predecessor policy not found.")
        new_product = session.get(Product, req.new_product_id)
        if not new_product or new_product.deleted_at is not None:
            raise PolicyTermNotFoundError("Target product not found.")

        internal_ref = f"INT-{uuid.uuid4().hex[:10].upper()}"
        new_policy = Policy(
            policy_number=req.new_policy_number or internal_ref,
            internal_reference=internal_ref,
            client_id=old_policy.client_id,
            product_id=new_product.id,
            predecessor_policy_id=old_policy.id,
            status=PolicyStatus.ACTIVE,
            inception_date=req.coverage_start,
        )
        session.add(new_policy)
        session.flush()

        term = cls.register_term(
            session=session,
            policy_id=new_policy.id,
            coverage_start=req.coverage_start,
            coverage_end=req.coverage_end,
            sum_insured=req.sum_insured,
            net_premium=req.net_premium,
            total_premium=req.total_premium,
            agreed_cover=req.agreed_cover,
            source_type="carrier_switch",
            evidence_document_id=req.evidence_document_id,
            status=PolicyTermStatus.CONFIRMED,
            actor=actor,
            commit=False,
        )
        session.commit()
        session.refresh(new_policy)
        session.refresh(term)
        return new_policy, term

    @classmethod
    def backfill_legacy_terms(
        cls,
        *,
        session: Session,
        actor: User | None = None,
        dry_run: bool = False,
    ) -> LegacyBackfillResult:
        """Repeatable backfill of confirmed PolicyTerm rows from evidenced RiskNotes and Renewals."""
        policies = list(
            session.exec(select(Policy).where(col(Policy.deleted_at).is_(None))).all()
        )
        terms_created = 0
        terms_existing = 0
        ambiguous_policy_ids: list[uuid.UUID] = []
        overlap_policy_ids: list[uuid.UUID] = []

        for pol in policies:
            evidenced_count = 0
            # Backfill from ISSUED RiskNotes with valid dates
            rns = list(
                session.exec(
                    select(RiskNote).where(
                        RiskNote.policy_id == pol.id,
                        col(RiskNote.deleted_at).is_(None),
                        RiskNote.status == RiskNoteStatus.ISSUED,
                        RiskNote.transaction_type != TransactionType.CANCELLATION,
                    )
                ).all()
            )
            for rn in rns:
                if (
                    rn.coverage_start
                    and rn.coverage_end
                    and rn.coverage_end >= rn.coverage_start
                ):
                    evidenced_count += 1
                    src_ref = f"rn:{rn.id}"
                    existing = session.exec(
                        select(PolicyTerm).where(
                            PolicyTerm.policy_id == pol.id,
                            PolicyTerm.source_reference == src_ref,
                            col(PolicyTerm.deleted_at).is_(None),
                        )
                    ).first()
                    if existing is not None:
                        terms_existing += 1
                    else:
                        terms_created += 1
                        if not dry_run:
                            cls.register_term(
                                session=session,
                                policy_id=pol.id,
                                coverage_start=rn.coverage_start,
                                coverage_end=rn.coverage_end,
                                net_premium=rn.net_premium,
                                total_premium=rn.total_amount,
                                agreed_cover=rn.cover_snapshot or {},
                                source_type="backfill_risk_note",
                                source_reference=src_ref,
                                risk_note_id=rn.id,
                                status=PolicyTermStatus.CONFIRMED,
                                actor=actor,
                                commit=False,
                            )

            # Backfill from COMPLETED Renewals with explicit dates (e.g. Medical policies without Risk Notes)
            completed_renewals = list(
                session.exec(
                    select(Renewal).where(
                        Renewal.policy_id == pol.id,
                        col(Renewal.deleted_at).is_(None),
                        Renewal.status == RenewalStatus.COMPLETED,
                    )
                ).all()
            )
            for ren in completed_renewals:
                if (
                    ren.renewal_period_start
                    and ren.renewal_period_end
                    and ren.renewal_period_end >= ren.renewal_period_start
                ):
                    evidenced_count += 1
                    src_ref = f"ren:{ren.id}"
                    existing = session.exec(
                        select(PolicyTerm).where(
                            PolicyTerm.policy_id == pol.id,
                            PolicyTerm.source_reference == src_ref,
                            col(PolicyTerm.deleted_at).is_(None),
                        )
                    ).first()
                    if existing is not None:
                        terms_existing += 1
                    else:
                        terms_created += 1
                        if not dry_run:
                            cls.register_term(
                                session=session,
                                policy_id=pol.id,
                                coverage_start=ren.renewal_period_start,
                                coverage_end=ren.renewal_period_end,
                                total_premium=(
                                    ren.agreed_premium
                                    if ren.agreed_premium is not None
                                    else ren.proposed_premium
                                ),
                                source_type="backfill_renewal",
                                source_reference=src_ref,
                                status=PolicyTermStatus.CONFIRMED,
                                actor=actor,
                                commit=False,
                            )

            # Check existing manual terms too
            existing_terms = cls.list_terms(session=session, policy_id=pol.id)
            if evidenced_count == 0 and len(existing_terms) == 0:
                ambiguous_policy_ids.append(pol.id)
                if not dry_run:
                    session.add(
                        Activity(
                            client_id=pol.client_id,
                            policy_id=pol.id,
                            activity_type=ActivityType.REMINDER,
                            body=(
                                f"Migration review required: policy {pol.policy_number} "
                                "has no evidenced coverage dates. Confirm term dates manually."
                            ),
                            created_by_id=actor.id if actor else None,
                        )
                    )
            else:
                anomalies = _detect_anomalies(existing_terms)
                if any(a.kind == "overlap" for a in anomalies):
                    overlap_policy_ids.append(pol.id)

        if not dry_run:
            session.commit()

        return LegacyBackfillResult(
            dry_run=dry_run,
            policies_scanned=len(policies),
            terms_created=terms_created,
            terms_existing=terms_existing,
            ambiguous_queued=len(ambiguous_policy_ids),
            overlaps_flagged=len(overlap_policy_ids),
            ambiguous_policy_ids=ambiguous_policy_ids,
            overlap_policy_ids=overlap_policy_ids,
        )

    @classmethod
    def generate_t2_policy_register(
        cls,
        *,
        session: Session,
        as_of: date | None = None,
        insurer_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
        status: str | None = None,
        viewer: User | None = None,
    ) -> T2PolicyRegisterResponse:
        """T2 Policy Register: clients, carriers, policy numbers, subjects, sums, dates, status, and paid amounts."""
        target_date = as_of or get_nairobi_today()
        policies = list(
            session.exec(select(Policy).where(col(Policy.deleted_at).is_(None))).all()
        )
        rows: list[T2PolicyRegisterRow] = []

        for pol in policies:
            product = session.get(Product, pol.product_id) if pol.product_id else None
            if (
                product
                and product.is_medical
                and viewer
                and not (
                    viewer.is_superuser
                    or viewer.role == UserRole.ADMIN
                    or viewer.can_access_medical
                )
            ):
                continue
            if product_id and pol.product_id != product_id:
                continue
            if insurer_id and (product is None or product.insurer_id != insurer_id):
                continue

            client = session.get(Client, pol.client_id)
            insurer = (
                session.get(Insurer, product.insurer_id)
                if product and product.insurer_id
                else None
            )

            terms = cls.list_terms(session=session, policy_id=pol.id)
            selected_term: PolicyTerm | None = None
            for t in terms:
                if _is_term_effective_on(t, target_date):
                    selected_term = t
            if selected_term is None and terms:
                # Pick latest historical term <= target_date if none active
                past = [t for t in terms if t.coverage_start <= target_date]
                if past:
                    selected_term = past[-1]

            effective_status = (
                "Active"
                if (selected_term and _is_term_effective_on(selected_term, target_date))
                else (
                    selected_term.status.value.title()
                    if selected_term
                    else pol.status.value
                )
            )
            if status and effective_status.lower() != status.lower():
                continue

            # Determine insured subject summary from agreed_cover or product
            projection = (
                cls._project_term(session, selected_term, target_date)
                if selected_term
                else None
            )
            cover = projection.agreed_cover if projection else {}
            subject = (
                cover.get("insured_subject")
                or (cover.get("vehicle") or {}).get("registration_number")
                or cover.get("insured_location")
                or cover.get("principal_name")
                or (product.name if product else "Unspecified")
            )

            # Calculate paid amount as of target_date: prefer Phase 6 PremiumObligation + DirectSettlementAllocation,
            # falling back to legacy Invoice if no obligations exist; distinguish unknown from zero.
            from app.models import PremiumObligation
            from app.services.settlement_commission import SettlementCommissionService

            premium_paid: Decimal | None = None
            payment_status = "unknown"
            obl_stmt = select(PremiumObligation).where(
                PremiumObligation.policy_id == pol.id,
                col(PremiumObligation.deleted_at).is_(None),
                PremiumObligation.issue_date <= target_date,
            )
            if selected_term is not None:
                obls = [
                    o
                    for o in session.exec(obl_stmt).all()
                    if o.policy_term_id is None or o.policy_term_id == selected_term.id
                ]
            else:
                obls = list(session.exec(obl_stmt).all())

            if obls:
                tot_allocated = Decimal("0.00")
                tot_outstanding = Decimal("0.00")
                for obl in obls:
                    _adj_net, allocated, outstanding = (
                        SettlementCommissionService._obligation_outstanding_as_of(
                            session, obl, target_date
                        )
                    )
                    tot_allocated += allocated
                    tot_outstanding += outstanding
                premium_paid = _q2(tot_allocated)
                if tot_outstanding <= Decimal("0.00"):
                    payment_status = "paid"
                elif tot_allocated > Decimal("0.00"):
                    payment_status = "partial"
                else:
                    payment_status = "unpaid"
            else:
                rn_ids = list(
                    session.exec(
                        select(RiskNote.id).where(
                            col(RiskNote.policy_id) == pol.id,
                            col(RiskNote.deleted_at).is_(None),
                        )
                    ).all()
                )
                if rn_ids:
                    inv_ids = list(
                        session.exec(
                            select(InvoiceLineItem.invoice_id).where(
                                InvoiceLineItem.risk_note_id.in_(rn_ids)  # type: ignore[attr-defined]
                            )
                        ).all()
                    )
                    if inv_ids:
                        invs = list(
                            session.exec(
                                select(Invoice).where(
                                    Invoice.id.in_(inv_ids),  # type: ignore[attr-defined]
                                    col(Invoice.deleted_at).is_(None),
                                )
                            ).all()
                        )
                        if invs:
                            total_invoiced = sum(
                                (inv.total_amount for inv in invs), Decimal("0.00")
                            )
                            total_balance = sum(
                                (inv.balance_due for inv in invs), Decimal("0.00")
                            )
                            premium_paid = _q2(total_invoiced - total_balance)
                            if total_balance <= Decimal("0.00"):
                                payment_status = "paid"
                            elif premium_paid and premium_paid > Decimal("0.00"):
                                payment_status = "partial"
                            else:
                                payment_status = "unpaid"

            rows.append(
                T2PolicyRegisterRow(
                    policy_id=pol.id,
                    policy_number=pol.policy_number,
                    internal_reference=pol.internal_reference,
                    client_id=pol.client_id,
                    client_name=client.name if client else "Unknown",
                    insurer_id=insurer.id if insurer else None,
                    insurer_name=insurer.name if insurer else None,
                    product_id=product.id if product else None,
                    product_name=product.name if product else None,
                    insured_subject=str(subject),
                    sum_insured=projection.sum_insured if projection else None,
                    term_id=selected_term.id if selected_term else None,
                    coverage_start=(
                        selected_term.coverage_start if selected_term else None
                    ),
                    coverage_end=(
                        selected_term.coverage_end if selected_term else None
                    ),
                    status=effective_status,
                    total_premium=(projection.total_premium if projection else None),
                    premium_paid=premium_paid,
                    payment_status=payment_status,
                )
            )

        return T2PolicyRegisterResponse(
            as_of=target_date,
            total_count=len(rows),
            rows=rows,
        )

    @staticmethod
    def t2_to_csv(report: T2PolicyRegisterResponse) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Policy Number",
                "Internal Ref",
                "Client",
                "Insurer",
                "Product",
                "Insured Subject",
                "Sum Insured (KES)",
                "Coverage Start",
                "Coverage End",
                "Status",
                "Total Premium (KES)",
                "Premium Paid (KES)",
                "Payment Status",
            ]
        )
        for r in report.rows:
            writer.writerow(
                [
                    r.policy_number,
                    r.internal_reference or "",
                    r.client_name,
                    r.insurer_name or "",
                    r.product_name or "",
                    r.insured_subject,
                    str(r.sum_insured) if r.sum_insured is not None else "",
                    r.coverage_start.isoformat() if r.coverage_start else "",
                    r.coverage_end.isoformat() if r.coverage_end else "",
                    r.status,
                    str(r.total_premium) if r.total_premium is not None else "",
                    str(r.premium_paid) if r.premium_paid is not None else "UNKNOWN",
                    r.payment_status,
                ]
            )
        return buf.getvalue()
