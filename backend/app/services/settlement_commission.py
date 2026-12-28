"""Phase 6 service: direct insurer premium settlement, dated reversals, credit notes, monthly commission reconciliation, and T3/T4/T5 reports."""

import csv
import io
import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlmodel import Session, col, select

from app.models import (
    Client,
    CommissionAdjustment,
    CommissionAllocation,
    CommissionEntitlement,
    CommissionReceipt,
    DirectSettlementAllocation,
    DirectSettlementReceipt,
    DirectSettlementReversal,
    Document,
    DocumentEntityType,
    DocumentType,
    Insurer,
    InsurerCommissionConfirmation,
    Policy,
    PolicyTerm,
    PolicyTermStatus,
    PremiumAdjustment,
    PremiumObligation,
    Product,
    Renewal,
    TermEndorsement,
    User,
    get_datetime_utc,
    get_nairobi_today,
)
from app.services.agency_profile import (
    AgencyProfileService,
    generate_prefixed_reference,
)


class SettlementError(Exception):
    """Base error for settlement and commission reconciliation."""


class SettlementNotFoundError(SettlementError):
    """Raised when an obligation, receipt, entitlement, or document is not found."""


class SettlementValidationError(SettlementError):
    """Raised when settlement/commission invariants or authority rules are violated."""


class SettlementConflictError(SettlementError):
    """Raised on over-allocation or duplicate conflict."""


class PremiumObligationCreate(BaseModel):
    endorsement_id: uuid.UUID | None = None
    client_id: uuid.UUID
    insurer_id: uuid.UUID
    policy_id: uuid.UUID | None = None
    policy_term_id: uuid.UUID | None = None
    payer_name: str | None = None
    transaction_type: str = "new_business"
    issue_date: date
    due_date: date
    amount: Decimal
    issue_authorized_debit_note: bool = False
    authorized_by_carrier: bool = False


class DirectSettlementReceiptCreate(BaseModel):
    client_id: uuid.UUID
    insurer_id: uuid.UUID
    payer_name: str | None = None
    reference: str
    payment_date: date
    amount: Decimal
    evidence_document_id: uuid.UUID | None = None


class DirectSettlementAllocationCreate(BaseModel):
    receipt_id: uuid.UUID
    obligation_id: uuid.UUID
    amount: Decimal
    allocation_date: date


class DirectSettlementReversalCreate(BaseModel):
    effective_date: date
    reason: str


class PremiumAdjustmentCreate(BaseModel):
    obligation_id: uuid.UUID
    adjustment_type: str  # credit_note | endorsement_debit | external_refund
    effective_date: date
    amount: Decimal
    reason: str


class CommissionArrangement(BaseModel):
    effective_from: date
    rate_percent: Decimal = Field(ge=0, le=100, decimal_places=4)
    calculation_base: Literal["net_premium", "total_premium"]
    earning_condition: Literal["on_settlement", "on_cover", "on_insurer_confirmation"]


def _arrangement(product: Product, start: date) -> CommissionArrangement:
    """Product settings are admin-only. Select by inception, never by posting date."""
    raw = (product.product_details or {}).get("commission_arrangements")
    if raw is None:
        return CommissionArrangement(
            effective_from=date.min,
            rate_percent=product.default_commission_rate,
            calculation_base="net_premium",
            earning_condition="on_settlement",
        )
    try:
        rules = [CommissionArrangement.model_validate(row) for row in raw]
    except (ValidationError, TypeError) as exc:
        raise SettlementValidationError(
            "Invalid product commission arrangements."
        ) from exc
    eligible = [rule for rule in rules if rule.effective_from <= start]
    if not eligible or len({r.effective_from for r in eligible}) != len(eligible):
        raise SettlementValidationError("Missing or ambiguous commission arrangement.")
    return max(eligible, key=lambda rule: rule.effective_from)


class CommissionEntitlementCreate(BaseModel):
    endorsement_id: uuid.UUID | None = None
    insurer_id: uuid.UUID
    policy_id: uuid.UUID
    policy_term_id: uuid.UUID
    product_id: uuid.UUID | None = None
    calculation_base: str = "net_premium"
    rate_percent: Decimal
    earning_condition: str = "on_settlement"
    expected_amount: Decimal
    earned_amount: Decimal = Decimal("0.00")
    withholding_tax: Decimal = Decimal("0.00")
    other_deductions: Decimal = Decimal("0.00")
    due_date: date
    earned_date: date | None = None
    source_settlement_id: uuid.UUID | None = None


class CommissionReceiptCreate(BaseModel):
    insurer_id: uuid.UUID
    reference: str
    receipt_date: date
    amount_received: Decimal
    statement_document_id: uuid.UUID | None = None


class CommissionAllocationCreate(BaseModel):
    receipt_id: uuid.UUID
    entitlement_id: uuid.UUID
    allocated_amount: Decimal
    allocation_date: date


class CommissionAdjustmentCreate(BaseModel):
    entitlement_id: uuid.UUID
    adjustment_type: str  # adjustment | reversal
    effective_date: date
    amount: Decimal
    reason: str


class T3PremiumAgeingRow(BaseModel):
    obligation_id: uuid.UUID
    reference_number: str
    authorized_debit_note_number: str | None = None
    client_id: uuid.UUID
    client_name: str
    insurer_id: uuid.UUID
    insurer_name: str
    issue_date: date
    due_date: date
    original_amount: Decimal
    adjustments_net: Decimal
    allocated_amount: Decimal
    outstanding_amount: Decimal
    days_overdue: int
    ageing_bucket: str


class T3PremiumAgeingResponse(BaseModel):
    as_of: date
    total_outstanding: Decimal
    rows: list[T3PremiumAgeingRow] = Field(default_factory=list)


class T4PaymentRegisterRow(BaseModel):
    receipt_id: uuid.UUID
    reference: str
    client_id: uuid.UUID
    client_name: str
    insurer_id: uuid.UUID
    insurer_name: str
    recipient_type: str
    payment_date: date
    amount: Decimal
    allocated_amount: Decimal
    unmatched_amount: Decimal
    reversed_amount: Decimal
    agency_cash_impact: Decimal
    is_reversed: bool


class T4PaymentRegisterResponse(BaseModel):
    as_of: date
    total_verified: Decimal
    total_allocated: Decimal
    total_unmatched: Decimal
    total_reversed: Decimal
    agency_cash_total: Decimal
    rows: list[T4PaymentRegisterRow] = Field(default_factory=list)


class T5CommissionRow(BaseModel):
    endorsement_id: uuid.UUID | None = None
    entitlement_id: uuid.UUID
    insurer_id: uuid.UUID
    insurer_name: str
    policy_id: uuid.UUID
    policy_number: str
    policy_term_id: uuid.UUID
    due_date: date
    expected_amount: Decimal
    earned_amount: Decimal
    adjustments_net: Decimal
    allocated_amount: Decimal
    withholding_tax: Decimal
    other_deductions: Decimal
    total_deductions: Decimal
    outstanding_amount: Decimal
    overpaid_amount: Decimal
    days_overdue: int


class T5CommissionReconciliationResponse(BaseModel):
    as_of: date
    total_expected: Decimal
    total_earned: Decimal
    total_received: Decimal
    total_allocated: Decimal
    total_unmatched_cash: Decimal
    total_withholding: Decimal
    total_other_deductions: Decimal
    total_deductions: Decimal
    total_outstanding: Decimal
    total_overpaid: Decimal
    month_received: Decimal
    month_allocated: Decimal
    rows: list[T5CommissionRow] = Field(default_factory=list)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ageing_bucket(days_overdue: int) -> str:
    if days_overdue <= 0:
        return "current"
    if days_overdue <= 30:
        return "1_30"
    if days_overdue <= 60:
        return "31_60"
    if days_overdue <= 90:
        return "61_90"
    return "90_plus"


def _endorsement(
    session: Session, term_id: uuid.UUID | None, endorsement_id: uuid.UUID | None
) -> TermEndorsement | None:
    if not endorsement_id:
        return None
    change = session.get(TermEndorsement, endorsement_id)
    if not change or change.term_id != term_id or change.total_delta <= 0:
        raise SettlementValidationError(
            "A positive endorsement on this term is required."
        )
    return change


class SettlementCommissionService:
    """Owns direct insurer settlement, dated reversals, credit notes, and monthly commission reconciliation."""

    # ==========================================
    # Direct Premium Obligations & Settlement (R7a / R4c)
    # ==========================================

    @staticmethod
    def create_obligation(
        *,
        session: Session,
        req: PremiumObligationCreate,
    ) -> PremiumObligation:
        if req.amount <= Decimal("0.00"):
            raise SettlementValidationError("Obligation amount must be positive.")
        if req.issue_authorized_debit_note and not req.authorized_by_carrier:
            raise SettlementValidationError(
                "Unauthorized debit note rejected: carrier authorization is required."
            )
        if session.get(Client, req.client_id) is None:
            raise SettlementNotFoundError("Client not found.")
        if session.get(Insurer, req.insurer_id) is None:
            raise SettlementNotFoundError("Insurer not found.")

        if req.policy_term_id and not req.policy_id:
            raise SettlementValidationError("A term requires its policy.")
        if req.policy_id:
            policy = session.get(Policy, req.policy_id)
            product = (
                session.get(Product, policy.product_id)
                if policy and policy.product_id
                else None
            )
            if (
                not policy
                or policy.deleted_at
                or policy.client_id != req.client_id
                or not product
                or product.insurer_id != req.insurer_id
            ):
                raise SettlementValidationError(
                    "Policy must match the client and insurer."
                )
            if req.policy_term_id:
                term = session.get(PolicyTerm, req.policy_term_id)
                if not term or term.deleted_at or term.policy_id != policy.id:
                    raise SettlementValidationError(
                        "Term must belong to the selected policy."
                    )

        if (req.transaction_type == "endorsement") != bool(req.endorsement_id):
            raise SettlementValidationError(
                "An endorsement obligation requires the exact endorsement."
            )
        if req.endorsement_id:
            _endorsement(session, req.policy_term_id, req.endorsement_id)

        ref = f"OBL-{uuid.uuid4().hex[:8].upper()}"
        debit_note_num: str | None = None
        if req.issue_authorized_debit_note:
            inv_prefix = AgencyProfileService.get_prefix(
                session, "invoice_prefix", "INV"
            )
            debit_note_num = generate_prefixed_reference(inv_prefix, 8)

        obl = PremiumObligation(
            client_id=req.client_id,
            insurer_id=req.insurer_id,
            policy_id=req.policy_id,
            policy_term_id=req.policy_term_id,
            payer_name=req.payer_name,
            transaction_type=req.transaction_type,
            endorsement_id=req.endorsement_id,
            reference_number=ref,
            authorized_debit_note_number=debit_note_num,
            issue_date=req.issue_date,
            due_date=req.due_date,
            amount=_q2(req.amount),
        )
        session.add(obl)
        session.commit()
        session.refresh(obl)
        return obl

    @staticmethod
    def record_direct_receipt(
        *,
        session: Session,
        req: DirectSettlementReceiptCreate,
        actor: User,
    ) -> DirectSettlementReceipt:
        """Record a verified direct insurer receipt idempotently. Agency cash stays strictly zero."""
        if req.amount <= Decimal("0.00"):
            raise SettlementValidationError("Receipt amount must be positive.")
        if not req.reference.strip():
            raise SettlementValidationError("Receipt reference is required.")
        if session.get(Client, req.client_id) is None:
            raise SettlementNotFoundError("Client not found.")
        if session.get(Insurer, req.insurer_id) is None:
            raise SettlementNotFoundError("Insurer not found.")
        if req.evidence_document_id is not None:
            evidence = session.get(
                Document, req.evidence_document_id, with_for_update=True
            )
            if not evidence:
                raise SettlementNotFoundError("Evidence document not found.")
            if evidence.document_type != DocumentType.INSURER_RECEIPT:
                raise SettlementValidationError(
                    "A verified insurer receipt is required."
                )
            if evidence.entity_type == DocumentEntityType.RENEWAL:
                renewal = session.get(Renewal, evidence.entity_id)
                policy = session.get(Policy, renewal.policy_id) if renewal else None
                product = (
                    session.get(Product, policy.product_id)
                    if policy and policy.product_id
                    else None
                )
                if (
                    not policy
                    or policy.client_id != req.client_id
                    or not product
                    or product.insurer_id != req.insurer_id
                ):
                    raise SettlementValidationError(
                        "Receipt does not match the renewal client and insurer."
                    )
            elif (
                evidence.entity_type != DocumentEntityType.CLIENT
                or evidence.entity_id != req.client_id
            ):
                raise SettlementValidationError("Receipt must match the client.")
            linked = session.exec(
                select(DirectSettlementReceipt).where(
                    DirectSettlementReceipt.evidence_document_id == evidence.id
                )
            ).first()
            if linked and (
                linked.reference != req.reference.strip()
                or linked.insurer_id != req.insurer_id
            ):
                raise SettlementValidationError("Receipt evidence is already posted.")

        # Idempotent replay by (insurer_id, reference)
        existing = session.exec(
            select(DirectSettlementReceipt).where(
                DirectSettlementReceipt.insurer_id == req.insurer_id,
                DirectSettlementReceipt.reference == req.reference.strip(),
                col(DirectSettlementReceipt.deleted_at).is_(None),
            )
        ).first()
        if existing is not None:
            if (
                existing.client_id != req.client_id
                or existing.amount != _q2(req.amount)
                or existing.payment_date != req.payment_date
                or existing.evidence_document_id != req.evidence_document_id
            ):
                raise SettlementValidationError(
                    "Receipt reference already has different details."
                )
            return existing

        receipt = DirectSettlementReceipt(
            client_id=req.client_id,
            insurer_id=req.insurer_id,
            payer_name=req.payer_name,
            recipient_type="insurer",
            reference=req.reference.strip(),
            payment_date=req.payment_date,
            amount=_q2(req.amount),
            agency_cash_impact=Decimal("0.00"),
            evidence_document_id=req.evidence_document_id,
            verified_by_id=actor.id,
            verified_at=get_datetime_utc(),
        )
        session.add(receipt)
        session.commit()
        session.refresh(receipt)
        return receipt

    @classmethod
    def _is_receipt_reversed_as_of(
        cls, session: Session, receipt_id: uuid.UUID, as_of: date
    ) -> bool:
        rev = session.exec(
            select(DirectSettlementReversal).where(
                DirectSettlementReversal.receipt_id == receipt_id,
                DirectSettlementReversal.effective_date <= as_of,
            )
        ).first()
        return rev is not None

    @classmethod
    def _obligation_outstanding_as_of(
        cls, session: Session, obl: PremiumObligation, as_of: date
    ) -> tuple[Decimal, Decimal, Decimal]:
        """Return (adjustments_net, allocated_active, outstanding) as of cutoff date."""
        adjs = list(
            session.exec(
                select(PremiumAdjustment).where(
                    PremiumAdjustment.obligation_id == obl.id,
                    PremiumAdjustment.effective_date <= as_of,
                )
            ).all()
        )
        adj_net = Decimal("0.00")
        for adj in adjs:
            if adj.adjustment_type == "endorsement_debit":
                adj_net += adj.amount
            elif adj.adjustment_type in ("credit_note", "external_refund"):
                adj_net -= adj.amount

        allocs = list(
            session.exec(
                select(DirectSettlementAllocation).where(
                    DirectSettlementAllocation.obligation_id == obl.id,
                    DirectSettlementAllocation.allocation_date <= as_of,
                    col(DirectSettlementAllocation.deleted_at).is_(None),
                )
            ).all()
        )
        allocated = Decimal("0.00")
        for al in allocs:
            if not cls._is_receipt_reversed_as_of(session, al.receipt_id, as_of):
                allocated += al.amount

        outstanding = max(Decimal("0.00"), obl.amount + adj_net - allocated)
        return _q2(adj_net), _q2(allocated), _q2(outstanding)

    @classmethod
    def _check_capacity(
        cls, session: Session, obl: PremiumObligation, start: date, amount: Decimal
    ) -> None:
        """Caller locks the obligation. Reversals and debits can only increase capacity."""
        if start < obl.issue_date or amount <= 0:
            raise SettlementValidationError(
                "Check the obligation issue date and positive amount."
            )
        dates = {start}
        dates.update(
            session.exec(
                select(col(DirectSettlementAllocation.allocation_date)).where(
                    DirectSettlementAllocation.obligation_id == obl.id,
                    col(DirectSettlementAllocation.deleted_at).is_(None),
                    DirectSettlementAllocation.allocation_date > start,
                )
            ).all()
        )
        dates.update(
            session.exec(
                select(col(PremiumAdjustment.effective_date)).where(
                    PremiumAdjustment.obligation_id == obl.id,
                    PremiumAdjustment.effective_date > start,
                    PremiumAdjustment.adjustment_type != "endorsement_debit",
                )
            ).all()
        )
        for cutoff in sorted(dates):
            remaining = cls._obligation_outstanding_as_of(session, obl, cutoff)[2]
            if amount > remaining:
                raise SettlementConflictError(
                    f"Over-allocation rejected: remaining obligation balance is {remaining} on {cutoff}."
                )

    @classmethod
    def allocate_direct_receipt(
        cls,
        *,
        session: Session,
        req: DirectSettlementAllocationCreate,
        actor: User,
    ) -> DirectSettlementAllocation:
        """Allocate verified direct insurer receipt to an obligation under lock, preventing over-allocation and cross-client/insurer mismatches."""
        if req.amount <= Decimal("0.00"):
            raise SettlementValidationError("Allocation amount must be positive.")

        receipt = session.get(
            DirectSettlementReceipt, req.receipt_id, with_for_update=True
        )
        if not receipt or receipt.deleted_at is not None:
            raise SettlementNotFoundError("Direct settlement receipt not found.")
        obl = session.get(PremiumObligation, req.obligation_id, with_for_update=True)
        if not obl or obl.deleted_at is not None:
            raise SettlementNotFoundError("Premium obligation not found.")

        if receipt.client_id != obl.client_id:
            raise SettlementValidationError(
                "Cross-client allocation rejected: receipt and obligation belong to different clients."
            )
        if receipt.insurer_id != obl.insurer_id:
            raise SettlementValidationError(
                "Wrong-recipient allocation rejected: receipt and obligation belong to different insurers."
            )
        any_reversal = session.exec(
            select(DirectSettlementReversal).where(
                DirectSettlementReversal.receipt_id == receipt.id
            )
        ).first()
        if any_reversal is not None:
            raise SettlementValidationError(
                "Cannot allocate a reversed settlement receipt."
            )

        q_amt = _q2(req.amount)

        # Idempotent replay if identical (receipt, obligation, amount, date) already exists
        dup = session.exec(
            select(DirectSettlementAllocation).where(
                DirectSettlementAllocation.receipt_id == receipt.id,
                DirectSettlementAllocation.obligation_id == obl.id,
                DirectSettlementAllocation.amount == q_amt,
                DirectSettlementAllocation.allocation_date == req.allocation_date,
                col(DirectSettlementAllocation.deleted_at).is_(None),
            )
        ).first()
        if dup is not None:
            return dup

        # Check remaining receipt balance
        used_on_receipt = sum(
            (
                a.amount
                for a in session.exec(
                    select(DirectSettlementAllocation).where(
                        DirectSettlementAllocation.receipt_id == receipt.id,
                        col(DirectSettlementAllocation.deleted_at).is_(None),
                    )
                ).all()
            ),
            Decimal("0.00"),
        )
        if used_on_receipt + q_amt > receipt.amount:
            raise SettlementConflictError(
                f"Over-allocation rejected: remaining receipt balance is {receipt.amount - used_on_receipt}."
            )

        if req.allocation_date < receipt.payment_date:
            raise SettlementValidationError("Cannot allocate before payment.")
        cls._check_capacity(session, obl, req.allocation_date, q_amt)

        alloc = DirectSettlementAllocation(
            receipt_id=receipt.id,
            obligation_id=obl.id,
            amount=q_amt,
            allocation_date=req.allocation_date,
            recorded_by_id=actor.id,
        )
        session.add(alloc)
        session.commit()
        session.refresh(alloc)
        return alloc

    @staticmethod
    def reverse_direct_receipt(
        *,
        session: Session,
        receipt_id: uuid.UUID,
        req: DirectSettlementReversalCreate,
        actor: User,
    ) -> DirectSettlementReversal:
        """Post an append-only dated reversal without mutating the original receipt or allocations."""
        receipt = session.get(DirectSettlementReceipt, receipt_id, with_for_update=True)
        if not receipt or receipt.deleted_at is not None:
            raise SettlementNotFoundError("Direct settlement receipt not found.")
        if req.effective_date < receipt.payment_date:
            raise SettlementValidationError("Cannot reverse before payment.")
        if not req.reason.strip():
            raise SettlementValidationError("Reversal reason is required.")
        existing = session.exec(
            select(DirectSettlementReversal).where(
                DirectSettlementReversal.receipt_id == receipt_id
            )
        ).first()
        if existing is not None:
            return existing

        rev = DirectSettlementReversal(
            receipt_id=receipt_id,
            effective_date=req.effective_date,
            reason=req.reason.strip(),
            actor_id=actor.id,
        )
        session.add(rev)
        session.commit()
        session.refresh(rev)
        return rev

    @staticmethod
    def record_premium_adjustment(
        *,
        session: Session,
        req: PremiumAdjustmentCreate,
        actor: User,
    ) -> PremiumAdjustment:
        """Record an append-only credit note, endorsement debit, or external refund."""
        if req.amount <= Decimal("0.00"):
            raise SettlementValidationError("Adjustment amount must be positive.")
        if req.adjustment_type not in (
            "credit_note",
            "endorsement_debit",
            "external_refund",
        ):
            raise SettlementValidationError("Invalid adjustment_type.")
        if not req.reason.strip():
            raise SettlementValidationError("Adjustment reason is required.")
        obl = session.get(PremiumObligation, req.obligation_id, with_for_update=True)
        if obl is None:
            raise SettlementNotFoundError("Premium obligation not found.")

        if req.adjustment_type != "endorsement_debit":
            SettlementCommissionService._check_capacity(
                session, obl, req.effective_date, _q2(req.amount)
            )
        doc_num: str | None = None
        if req.adjustment_type == "credit_note":
            cn_prefix = AgencyProfileService.get_prefix(
                session, "credit_note_prefix", "CN"
            )
            doc_num = generate_prefixed_reference(cn_prefix, 8)

        adj = PremiumAdjustment(
            obligation_id=req.obligation_id,
            adjustment_type=req.adjustment_type,
            document_number=doc_num,
            effective_date=req.effective_date,
            amount=_q2(req.amount),
            reason=req.reason.strip(),
            actor_id=actor.id,
        )
        session.add(adj)
        session.commit()
        session.refresh(adj)
        return adj

    # ==========================================
    # Monthly Commission Reconciliation (R7b)
    # ==========================================

    @classmethod
    def _payment_date(
        cls,
        session: Session,
        term: PolicyTerm,
        client_id: uuid.UUID,
        insurer_id: uuid.UUID,
        source_id: uuid.UUID,
        cutoff: date,
        endorsement_id: uuid.UUID | None,
    ) -> date | None:
        """Replay only verified funds on this term, omitting receipts reversed by cutoff."""
        change = _endorsement(session, term.id, endorsement_id)
        premium = change.total_delta if change else term.total_premium
        transaction_types = ["endorsement"] if change else ["new_business", "renewal"]
        allocations = session.exec(
            select(DirectSettlementAllocation)
            .join(PremiumObligation)
            .join(
                DirectSettlementReceipt,
                col(DirectSettlementReceipt.id)
                == col(DirectSettlementAllocation.receipt_id),
            )
            .where(
                PremiumObligation.policy_term_id == term.id,
                PremiumObligation.endorsement_id == endorsement_id,
                col(PremiumObligation.transaction_type).in_(transaction_types),
                PremiumObligation.policy_id == term.policy_id,
                PremiumObligation.client_id == client_id,
                PremiumObligation.insurer_id == insurer_id,
                col(PremiumObligation.deleted_at).is_(None),
                col(DirectSettlementAllocation.deleted_at).is_(None),
                DirectSettlementReceipt.client_id == client_id,
                DirectSettlementReceipt.insurer_id == insurer_id,
                col(DirectSettlementReceipt.verified_at).is_not(None),
                col(DirectSettlementReceipt.verified_by_id).is_not(None),
                col(DirectSettlementReceipt.deleted_at).is_(None),
                DirectSettlementReceipt.payment_date <= cutoff,
                DirectSettlementAllocation.allocation_date <= cutoff,
            )
            .order_by(col(DirectSettlementAllocation.allocation_date))
        ).all()
        paid = Decimal(0)
        source_date = None
        full_date = None
        for allocation in allocations:
            if cls._is_receipt_reversed_as_of(session, allocation.receipt_id, cutoff):
                continue
            if allocation.receipt_id == source_id and not source_date:
                source_date = allocation.allocation_date
            paid += allocation.amount
            if premium and paid >= premium and not full_date:
                full_date = allocation.allocation_date
        return (
            full_date
            if source_date and full_date and source_date <= full_date
            else None
        )

    @classmethod
    def _earned_at(
        cls, session: Session, ent: CommissionEntitlement, cutoff: date
    ) -> bool:
        if not ent.earned_date or ent.earned_date > cutoff:
            return False
        if ent.earning_condition == "on_insurer_confirmation":
            return bool(
                ent.confirmation_document_id
                and ent.confirmed_by_id
                and ent.confirmed_at
            )
        if ent.earning_condition == "on_cover":
            return True
        term = session.get(PolicyTerm, ent.policy_term_id)
        policy = session.get(Policy, ent.policy_id)
        if not term or not policy or not ent.source_settlement_id:
            return False
        return (
            cls._payment_date(
                session,
                term,
                policy.client_id,
                ent.insurer_id,
                ent.source_settlement_id,
                cutoff,
                ent.endorsement_id,
            )
            is not None
        )

    @staticmethod
    def create_entitlement(
        *,
        session: Session,
        req: CommissionEntitlementCreate,
    ) -> CommissionEntitlement:
        term = session.get(PolicyTerm, req.policy_term_id, with_for_update=True)
        policy = session.get(Policy, req.policy_id)
        if (
            not policy
            or policy.deleted_at
            or not term
            or term.deleted_at
            or term.policy_id != policy.id
            or term.status != PolicyTermStatus.CONFIRMED
        ):
            raise SettlementValidationError(
                "A confirmed term of this policy is required."
            )
        product = session.get(Product, policy.product_id) if policy.product_id else None
        if (
            not product
            or product.insurer_id != req.insurer_id
            or req.product_id not in (None, product.id)
        ):
            raise SettlementValidationError(
                "Insurer and product must match the policy."
            )
        change = _endorsement(session, term.id, req.endorsement_id)
        effective = change.effective_date if change else term.coverage_start
        total = change.total_delta if change else term.total_premium
        net = change.net_delta if change else term.net_premium
        existing = session.exec(
            select(CommissionEntitlement).where(
                CommissionEntitlement.policy_term_id == term.id,
                CommissionEntitlement.endorsement_id == req.endorsement_id,
                col(CommissionEntitlement.deleted_at).is_(None),
            )
        ).first()
        if existing:
            try:
                rule = CommissionArrangement.model_validate(
                    {
                        "effective_from": effective,
                        "rate_percent": existing.rate_percent,
                        "calculation_base": existing.calculation_base,
                        "earning_condition": existing.earning_condition,
                    }
                )
            except ValidationError as exc:
                raise SettlementValidationError(
                    "Review the existing commission arrangement."
                ) from exc
        else:
            rule = _arrangement(product, effective)
        if (
            req.rate_percent != rule.rate_percent
            or req.calculation_base != rule.calculation_base
            or req.earning_condition != rule.earning_condition
        ):
            raise SettlementValidationError(
                "Commission terms differ from the effective arrangement."
            )
        base = net if rule.calculation_base == "net_premium" else total
        if base is None or base < 0:
            raise SettlementValidationError(
                "The configured premium base is unavailable."
            )
        expected = _q2(base * rule.rate_percent / Decimal(100))
        earned_date = None
        if rule.earning_condition == "on_cover":
            if req.source_settlement_id:
                raise SettlementValidationError(
                    "Cover-based earning does not use a receipt."
                )
            if effective <= get_nairobi_today():
                earned_date = effective
        elif rule.earning_condition == "on_insurer_confirmation":
            if req.source_settlement_id:
                raise SettlementValidationError(
                    "Insurer confirmation requires separate written evidence."
                )
        elif req.source_settlement_id:
            receipt = session.get(
                DirectSettlementReceipt, req.source_settlement_id, with_for_update=True
            )
            if (
                not receipt
                or receipt.deleted_at
                or not receipt.verified_at
                or receipt.insurer_id != product.insurer_id
                or receipt.client_id != policy.client_id
                or not total
            ):
                raise SettlementValidationError(
                    "Verified settlement for the same client and insurer required."
                )
            earned_date = SettlementCommissionService._payment_date(
                session,
                term,
                policy.client_id,
                product.insurer_id,
                receipt.id,
                get_nairobi_today(),
                req.endorsement_id,
            )
            if not earned_date:
                raise SettlementValidationError(
                    "Full payment allocated to this term is required."
                )
        earned = expected if earned_date else Decimal("0.00")
        if (
            req.expected_amount != expected
            or req.earned_amount != earned
            or req.earned_date != earned_date
            or min(req.withholding_tax, req.other_deductions) < 0
            or req.withholding_tax + req.other_deductions > earned
        ):
            raise SettlementValidationError(
                "Commission amounts or earning date do not match verified terms."
            )
        if existing and existing.earned_date:
            if (
                existing.source_settlement_id != req.source_settlement_id
                or existing.earned_date != earned_date
                or existing.withholding_tax != req.withholding_tax
                or existing.other_deductions != req.other_deductions
            ):
                raise SettlementValidationError(
                    "Use a dated correction for an earned entitlement."
                )
            return existing
        ent = existing or CommissionEntitlement(
            insurer_id=product.insurer_id,
            policy_id=policy.id,
            policy_term_id=term.id,
            endorsement_id=req.endorsement_id,
            product_id=product.id,
            calculation_base=rule.calculation_base,
            rate_percent=rule.rate_percent,
            earning_condition=rule.earning_condition,
            expected_amount=expected,
            due_date=req.due_date,
        )
        ent.earned_amount = earned
        ent.earned_date = earned_date
        ent.withholding_tax = _q2(req.withholding_tax)
        ent.other_deductions = _q2(req.other_deductions)
        ent.source_settlement_id = req.source_settlement_id
        session.add(ent)
        session.commit()
        session.refresh(ent)
        return ent

    @staticmethod
    def confirm_commission(
        *,
        session: Session,
        entitlement_id: uuid.UUID,
        req: InsurerCommissionConfirmation,
        actor: User,
    ) -> CommissionEntitlement:
        ent = session.get(
            CommissionEntitlement,
            entitlement_id,
            with_for_update=True,
            populate_existing=True,
        )
        if not ent or ent.deleted_at:
            raise SettlementNotFoundError("Commission entitlement not found.")
        if ent.earning_condition != "on_insurer_confirmation":
            raise SettlementValidationError(
                "The applied arrangement does not allow manual confirmation."
            )
        reference = req.reference.strip()
        if ent.earned_date:
            if (
                ent.confirmation_document_id,
                ent.earned_date,
                ent.confirmation_reference,
            ) == (req.document_id, req.confirmed_on, reference):
                return ent
            raise SettlementConflictError(
                "Use a dated correction for a confirmed entitlement."
            )
        term = session.get(PolicyTerm, ent.policy_term_id, with_for_update=True)
        if (
            not term
            or term.deleted_at
            or term.status != PolicyTermStatus.CONFIRMED
            or term.policy_id != ent.policy_id
        ):
            raise SettlementValidationError("A confirmed policy term is required.")
        if not reference or req.confirmed_on > get_nairobi_today():
            raise SettlementValidationError(
                "Supply an insurer reference and a non-future confirmation date."
            )
        doc = session.get(Document, req.document_id, with_for_update=True)
        if (
            not doc
            or doc.entity_type != DocumentEntityType.POLICY
            or doc.entity_id != ent.policy_id
            or doc.document_type != DocumentType.OTHER
            or (doc.doc_metadata or {}).get("commission_entitlement_id") != str(ent.id)
        ):
            raise SettlementValidationError(
                "Attach the insurer's written confirmation for this policy and entitlement."
            )
        from app.services.document import DocumentAccessDeniedError, DocumentService

        try:
            DocumentService.check_user_can_access(
                session=session,
                user=actor,
                document=doc,
                action="confirm_commission",
                audit=False,
            )
        except DocumentAccessDeniedError as exc:
            raise SettlementValidationError(
                "Sensitive document access required."
            ) from exc
        ent.confirmation_document_id = doc.id
        ent.confirmation_reference = reference
        ent.confirmed_by_id = actor.id
        ent.confirmed_at = get_datetime_utc()
        ent.earned_date = req.confirmed_on
        ent.earned_amount = ent.expected_amount
        session.add(ent)
        session.commit()
        session.refresh(ent)
        return ent

    @staticmethod
    def record_commission_receipt(
        *,
        session: Session,
        req: CommissionReceiptCreate,
        actor: User,
    ) -> CommissionReceipt:
        """Record an insurer commission payment once (idempotent by insurer + reference)."""
        if req.amount_received <= Decimal("0.00"):
            raise SettlementValidationError("amount_received must be positive.")
        if session.get(Insurer, req.insurer_id) is None:
            raise SettlementNotFoundError("Insurer not found.")
        if req.statement_document_id is not None:
            if session.get(Document, req.statement_document_id) is None:
                raise SettlementNotFoundError("Statement document not found.")

        existing = session.exec(
            select(CommissionReceipt).where(
                CommissionReceipt.insurer_id == req.insurer_id,
                CommissionReceipt.reference == req.reference.strip(),
                col(CommissionReceipt.deleted_at).is_(None),
            )
        ).first()
        if existing is not None:
            return existing

        rcp = CommissionReceipt(
            insurer_id=req.insurer_id,
            reference=req.reference.strip(),
            receipt_date=req.receipt_date,
            amount_received=_q2(req.amount_received),
            statement_document_id=req.statement_document_id,
            recorded_by_id=actor.id,
        )
        session.add(rcp)
        session.commit()
        session.refresh(rcp)
        return rcp

    @staticmethod
    def allocate_commission_receipt(
        *,
        session: Session,
        req: CommissionAllocationCreate,
        actor: User,
    ) -> CommissionAllocation:
        """Manually allocate an insurer commission payment across entitlements under lock."""
        if req.allocated_amount <= Decimal("0.00"):
            raise SettlementValidationError("allocated_amount must be positive.")

        rcp = session.get(CommissionReceipt, req.receipt_id, with_for_update=True)
        if not rcp or rcp.deleted_at is not None:
            raise SettlementNotFoundError("Commission receipt not found.")
        ent = session.get(
            CommissionEntitlement, req.entitlement_id, with_for_update=True
        )
        if not ent or ent.deleted_at is not None:
            raise SettlementNotFoundError("Commission entitlement not found.")

        if rcp.insurer_id != ent.insurer_id:
            raise SettlementValidationError(
                "Wrong-insurer commission allocation rejected."
            )

        if (
            req.allocation_date < rcp.receipt_date
            or not SettlementCommissionService._earned_at(
                session, ent, req.allocation_date
            )
        ):
            raise SettlementValidationError(
                "Cannot allocate before receipt and earning."
            )
        q_amt = _q2(req.allocated_amount)

        # Idempotent replay
        dup = session.exec(
            select(CommissionAllocation).where(
                CommissionAllocation.receipt_id == rcp.id,
                CommissionAllocation.entitlement_id == ent.id,
                CommissionAllocation.allocated_amount == q_amt,
                CommissionAllocation.allocation_date == req.allocation_date,
                col(CommissionAllocation.deleted_at).is_(None),
            )
        ).first()
        if dup is not None:
            return dup

        # Check remaining unallocated on receipt
        used_rcp = sum(
            (
                a.allocated_amount
                for a in session.exec(
                    select(CommissionAllocation).where(
                        CommissionAllocation.receipt_id == rcp.id,
                        col(CommissionAllocation.deleted_at).is_(None),
                    )
                ).all()
            ),
            Decimal("0.00"),
        )
        if used_rcp + q_amt > rcp.amount_received:
            raise SettlementConflictError(
                f"Over-allocation rejected: remaining receipt balance is {rcp.amount_received - used_rcp}."
            )

        # Check remaining owed on entitlement (accounting for adjustments/reversals)
        changes: dict[date, Decimal] = {req.allocation_date: -q_amt}
        for prior in session.exec(
            select(CommissionAllocation).where(
                CommissionAllocation.entitlement_id == ent.id,
                col(CommissionAllocation.deleted_at).is_(None),
            )
        ):
            changes[prior.allocation_date] = (
                changes.get(prior.allocation_date, Decimal(0)) - prior.allocated_amount
            )
        for adj in session.exec(
            select(CommissionAdjustment).where(
                CommissionAdjustment.entitlement_id == ent.id
            )
        ):
            delta = -adj.amount if adj.adjustment_type == "reversal" else adj.amount
            changes[adj.effective_date] = (
                changes.get(adj.effective_date, Decimal(0)) + delta
            )
        remaining = ent.earned_amount - ent.withholding_tax - ent.other_deductions
        for effective_date, delta in sorted(changes.items()):
            remaining += delta
            if effective_date >= req.allocation_date and remaining < 0:
                raise SettlementConflictError(
                    f"Over-allocation rejected on {effective_date}."
                )

        alloc = CommissionAllocation(
            receipt_id=rcp.id,
            entitlement_id=ent.id,
            allocated_amount=q_amt,
            allocation_date=req.allocation_date,
            recorded_by_id=actor.id,
        )
        session.add(alloc)
        session.commit()
        session.refresh(alloc)
        return alloc

    @staticmethod
    def record_commission_adjustment(
        *,
        session: Session,
        req: CommissionAdjustmentCreate,
        actor: User,
    ) -> CommissionAdjustment:
        if req.adjustment_type not in ("adjustment", "reversal"):
            raise SettlementValidationError("Invalid adjustment_type.")
        if not req.reason.strip():
            raise SettlementValidationError("Reason is required.")
        ent = session.get(
            CommissionEntitlement, req.entitlement_id, with_for_update=True
        )
        if not ent or ent.deleted_at:
            raise SettlementNotFoundError("Commission entitlement not found.")
        if (
            _q2(req.amount) <= 0
            or not ent.earned_date
            or req.effective_date < ent.earned_date
        ):
            raise SettlementValidationError(
                "Adjustments require a positive amount and an earned entitlement."
            )

        adj = CommissionAdjustment(
            entitlement_id=req.entitlement_id,
            adjustment_type=req.adjustment_type,
            effective_date=req.effective_date,
            amount=_q2(req.amount),
            reason=req.reason.strip(),
            actor_id=actor.id,
        )
        session.add(adj)
        session.commit()
        session.refresh(adj)
        return adj

    @staticmethod
    def list_obligations(
        *,
        session: Session,
        client_id: uuid.UUID | None = None,
        insurer_id: uuid.UUID | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[PremiumObligation]:
        stmt = select(PremiumObligation).where(
            col(PremiumObligation.deleted_at).is_(None)
        )
        if client_id:
            stmt = stmt.where(PremiumObligation.client_id == client_id)
        if insurer_id:
            stmt = stmt.where(PremiumObligation.insurer_id == insurer_id)
        return list(
            session.exec(
                stmt.order_by(PremiumObligation.due_date.desc())  # type: ignore[attr-defined]
                .offset(skip)
                .limit(limit)
            ).all()
        )

    @staticmethod
    def list_direct_receipts(
        *,
        session: Session,
        client_id: uuid.UUID | None = None,
        insurer_id: uuid.UUID | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[DirectSettlementReceipt]:
        stmt = select(DirectSettlementReceipt).where(
            col(DirectSettlementReceipt.deleted_at).is_(None)
        )
        if client_id:
            stmt = stmt.where(DirectSettlementReceipt.client_id == client_id)
        if insurer_id:
            stmt = stmt.where(DirectSettlementReceipt.insurer_id == insurer_id)
        return list(
            session.exec(
                stmt.order_by(DirectSettlementReceipt.payment_date.desc())  # type: ignore[attr-defined]
                .offset(skip)
                .limit(limit)
            ).all()
        )

    @staticmethod
    def list_commission_entitlements(
        *,
        session: Session,
        insurer_id: uuid.UUID | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[CommissionEntitlement]:
        stmt = select(CommissionEntitlement).where(
            col(CommissionEntitlement.deleted_at).is_(None)
        )
        if insurer_id:
            stmt = stmt.where(CommissionEntitlement.insurer_id == insurer_id)
        return list(
            session.exec(
                stmt.order_by(CommissionEntitlement.due_date.desc())  # type: ignore[attr-defined]
                .offset(skip)
                .limit(limit)
            ).all()
        )

    @staticmethod
    def list_commission_receipts(
        *,
        session: Session,
        insurer_id: uuid.UUID | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[CommissionReceipt]:
        stmt = select(CommissionReceipt).where(
            col(CommissionReceipt.deleted_at).is_(None)
        )
        if insurer_id:
            stmt = stmt.where(CommissionReceipt.insurer_id == insurer_id)
        return list(
            session.exec(
                stmt.order_by(CommissionReceipt.receipt_date.desc())  # type: ignore[attr-defined]
                .offset(skip)
                .limit(limit)
            ).all()
        )

    # ==========================================
    # Standard Reports T3, T4, T5 with Historical Cutoff
    # ==========================================

    @classmethod
    def generate_t3_premium_ageing(
        cls,
        *,
        session: Session,
        as_of: date | None = None,
        client_id: uuid.UUID | None = None,
        insurer_id: uuid.UUID | None = None,
    ) -> T3PremiumAgeingResponse:
        cutoff = as_of or get_nairobi_today()
        stmt = select(PremiumObligation).where(
            col(PremiumObligation.deleted_at).is_(None),
            PremiumObligation.issue_date <= cutoff,
        )
        if client_id:
            stmt = stmt.where(PremiumObligation.client_id == client_id)
        if insurer_id:
            stmt = stmt.where(PremiumObligation.insurer_id == insurer_id)

        rows: list[T3PremiumAgeingRow] = []
        total_out = Decimal("0.00")

        for obl in session.exec(stmt).all():
            adj_net, allocated, outstanding = cls._obligation_outstanding_as_of(
                session, obl, cutoff
            )
            cl = session.get(Client, obl.client_id)
            ins = session.get(Insurer, obl.insurer_id)
            days_overdue = (
                max(0, (cutoff - obl.due_date).days)
                if outstanding > Decimal("0.00")
                else 0
            )
            total_out += outstanding
            rows.append(
                T3PremiumAgeingRow(
                    obligation_id=obl.id,
                    reference_number=obl.reference_number,
                    authorized_debit_note_number=obl.authorized_debit_note_number,
                    client_id=obl.client_id,
                    client_name=cl.name if cl else "Unknown",
                    insurer_id=obl.insurer_id,
                    insurer_name=ins.name if ins else "Unknown",
                    issue_date=obl.issue_date,
                    due_date=obl.due_date,
                    original_amount=obl.amount,
                    adjustments_net=adj_net,
                    allocated_amount=allocated,
                    outstanding_amount=outstanding,
                    days_overdue=days_overdue,
                    ageing_bucket=_ageing_bucket(days_overdue),
                )
            )

        return T3PremiumAgeingResponse(
            as_of=cutoff,
            total_outstanding=_q2(total_out),
            rows=rows,
        )

    @classmethod
    def generate_t4_payment_register(
        cls,
        *,
        session: Session,
        as_of: date | None = None,
        client_id: uuid.UUID | None = None,
        insurer_id: uuid.UUID | None = None,
    ) -> T4PaymentRegisterResponse:
        cutoff = as_of or get_nairobi_today()
        stmt = select(DirectSettlementReceipt).where(
            col(DirectSettlementReceipt.deleted_at).is_(None),
            DirectSettlementReceipt.payment_date <= cutoff,
        )
        if client_id:
            stmt = stmt.where(DirectSettlementReceipt.client_id == client_id)
        if insurer_id:
            stmt = stmt.where(DirectSettlementReceipt.insurer_id == insurer_id)

        rows: list[T4PaymentRegisterRow] = []
        tot_ver = tot_alloc = tot_unmatched = tot_rev = tot_cash = Decimal("0.00")

        for rcp in session.exec(stmt).all():
            is_rev = cls._is_receipt_reversed_as_of(session, rcp.id, cutoff)
            allocs = list(
                session.exec(
                    select(DirectSettlementAllocation).where(
                        DirectSettlementAllocation.receipt_id == rcp.id,
                        DirectSettlementAllocation.allocation_date <= cutoff,
                        col(DirectSettlementAllocation.deleted_at).is_(None),
                    )
                ).all()
            )
            allocated = (
                Decimal("0.00")
                if is_rev
                else sum((a.amount for a in allocs), Decimal("0.00"))
            )
            reversed_amt = rcp.amount if is_rev else Decimal("0.00")
            unmatched = (
                Decimal("0.00")
                if is_rev
                else max(Decimal("0.00"), rcp.amount - allocated)
            )

            tot_ver += rcp.amount
            tot_alloc += allocated
            tot_unmatched += unmatched
            tot_rev += reversed_amt
            tot_cash += rcp.agency_cash_impact

            cl = session.get(Client, rcp.client_id)
            ins = session.get(Insurer, rcp.insurer_id)
            rows.append(
                T4PaymentRegisterRow(
                    receipt_id=rcp.id,
                    reference=rcp.reference,
                    client_id=rcp.client_id,
                    client_name=cl.name if cl else "Unknown",
                    insurer_id=rcp.insurer_id,
                    insurer_name=ins.name if ins else "Unknown",
                    recipient_type=rcp.recipient_type,
                    payment_date=rcp.payment_date,
                    amount=rcp.amount,
                    allocated_amount=_q2(allocated),
                    unmatched_amount=_q2(unmatched),
                    reversed_amount=_q2(reversed_amt),
                    agency_cash_impact=rcp.agency_cash_impact,
                    is_reversed=is_rev,
                )
            )

        return T4PaymentRegisterResponse(
            as_of=cutoff,
            total_verified=_q2(tot_ver),
            total_allocated=_q2(tot_alloc),
            total_unmatched=_q2(tot_unmatched),
            total_reversed=_q2(tot_rev),
            agency_cash_total=_q2(tot_cash),
            rows=rows,
        )

    @staticmethod
    def generate_t5_commission_reconciliation(
        *,
        session: Session,
        as_of: date | None = None,
        insurer_id: uuid.UUID | None = None,
    ) -> T5CommissionReconciliationResponse:
        cutoff = as_of or get_nairobi_today()
        month_start = cutoff.replace(day=1)
        ent_stmt = (
            select(CommissionEntitlement)
            .join(
                PolicyTerm, col(CommissionEntitlement.policy_term_id) == PolicyTerm.id
            )
            .where(
                col(CommissionEntitlement.deleted_at).is_(None),
                PolicyTerm.coverage_start <= cutoff,
            )
        )
        rcp_stmt = select(CommissionReceipt).where(
            col(CommissionReceipt.deleted_at).is_(None),
            CommissionReceipt.receipt_date <= cutoff,
        )
        if insurer_id:
            ent_stmt = ent_stmt.where(CommissionEntitlement.insurer_id == insurer_id)
            rcp_stmt = rcp_stmt.where(CommissionReceipt.insurer_id == insurer_id)

        receipts = list(session.exec(rcp_stmt).all())
        tot_received = sum((r.amount_received for r in receipts), Decimal("0.00"))

        rows: list[T5CommissionRow] = []
        total_overpaid = month_allocated = Decimal(0)
        tot_exp = tot_earned = tot_alloc = tot_wht = tot_other = tot_out = Decimal(
            "0.00"
        )

        for ent in session.exec(ent_stmt).all():
            change = _endorsement(session, ent.policy_term_id, ent.endorsement_id)
            if change and change.effective_date > cutoff:
                continue
            adjs = list(
                session.exec(
                    select(CommissionAdjustment).where(
                        CommissionAdjustment.entitlement_id == ent.id,
                        CommissionAdjustment.effective_date <= cutoff,
                    )
                ).all()
            )
            adj_net = Decimal("0.00")
            for a in adjs:
                if a.adjustment_type == "reversal":
                    adj_net -= a.amount
                else:
                    adj_net += a.amount

            allocs = list(
                session.exec(
                    select(CommissionAllocation).where(
                        CommissionAllocation.entitlement_id == ent.id,
                        CommissionAllocation.allocation_date <= cutoff,
                        col(CommissionAllocation.deleted_at).is_(None),
                    )
                ).all()
            )
            allocated = sum((a.allocated_amount for a in allocs), Decimal("0.00"))
            recognised = SettlementCommissionService._earned_at(session, ent, cutoff)
            withholding = ent.withholding_tax if recognised else Decimal(0)
            other = ent.other_deductions if recognised else Decimal(0)
            deductions = withholding + other
            earned_effective = ent.earned_amount if recognised else Decimal("0.00")
            balance = earned_effective + adj_net - allocated - deductions
            outstanding = max(Decimal(0), balance)
            overpaid = max(Decimal(0), -balance)
            total_overpaid += overpaid
            month_allocated += sum(
                (
                    a.allocated_amount
                    for a in allocs
                    if a.allocation_date >= month_start
                ),
                Decimal(0),
            )
            days_overdue = (
                max(0, (cutoff - ent.due_date).days)
                if outstanding > Decimal("0.00")
                else 0
            )

            tot_exp += ent.expected_amount
            tot_earned += earned_effective + adj_net
            tot_alloc += allocated
            tot_wht += withholding
            tot_other += other
            tot_out += outstanding

            ins = session.get(Insurer, ent.insurer_id)
            pol = session.get(Policy, ent.policy_id)
            rows.append(
                T5CommissionRow(
                    endorsement_id=ent.endorsement_id,
                    entitlement_id=ent.id,
                    insurer_id=ent.insurer_id,
                    insurer_name=ins.name if ins else "Unknown",
                    policy_id=ent.policy_id,
                    policy_number=pol.policy_number if pol else "Unknown",
                    policy_term_id=ent.policy_term_id,
                    due_date=ent.due_date,
                    expected_amount=ent.expected_amount,
                    earned_amount=_q2(earned_effective),
                    adjustments_net=_q2(adj_net),
                    allocated_amount=_q2(allocated),
                    withholding_tax=withholding,
                    other_deductions=other,
                    total_deductions=_q2(deductions),
                    overpaid_amount=_q2(overpaid),
                    outstanding_amount=_q2(outstanding),
                    days_overdue=days_overdue,
                )
            )

        unmatched_cash = max(Decimal("0.00"), tot_received - tot_alloc)
        return T5CommissionReconciliationResponse(
            as_of=cutoff,
            total_expected=_q2(tot_exp),
            total_overpaid=_q2(total_overpaid),
            month_received=_q2(
                sum(
                    (
                        r.amount_received
                        for r in receipts
                        if r.receipt_date >= month_start
                    ),
                    Decimal(0),
                )
            ),
            month_allocated=_q2(month_allocated),
            total_earned=_q2(tot_earned),
            total_received=_q2(tot_received),
            total_allocated=_q2(tot_alloc),
            total_unmatched_cash=_q2(unmatched_cash),
            total_withholding=_q2(tot_wht),
            total_other_deductions=_q2(tot_other),
            total_deductions=_q2(tot_wht + tot_other),
            total_outstanding=_q2(tot_out),
            rows=rows,
        )

    @staticmethod
    def t3_to_csv(report: T3PremiumAgeingResponse) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(
            [
                "Reference",
                "Debit Note",
                "Client",
                "Insurer",
                "Due Date",
                "Original (KES)",
                "Adjustments (KES)",
                "Allocated (KES)",
                "Outstanding (KES)",
                "Ageing",
            ]
        )
        for r in report.rows:
            w.writerow(
                [
                    r.reference_number,
                    r.authorized_debit_note_number or "",
                    r.client_name,
                    r.insurer_name,
                    r.due_date.isoformat(),
                    str(r.original_amount),
                    str(r.adjustments_net),
                    str(r.allocated_amount),
                    str(r.outstanding_amount),
                    r.ageing_bucket,
                ]
            )
        return buf.getvalue()

    @staticmethod
    def t4_to_csv(report: T4PaymentRegisterResponse) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(
            [
                "Reference",
                "Client",
                "Insurer",
                "Recipient",
                "Date",
                "Amount (KES)",
                "Allocated (KES)",
                "Unmatched (KES)",
                "Reversed (KES)",
                "Agency Cash (KES)",
            ]
        )
        for r in report.rows:
            w.writerow(
                [
                    r.reference,
                    r.client_name,
                    r.insurer_name,
                    r.recipient_type,
                    r.payment_date.isoformat(),
                    str(r.amount),
                    str(r.allocated_amount),
                    str(r.unmatched_amount),
                    str(r.reversed_amount),
                    str(r.agency_cash_impact),
                ]
            )
        return buf.getvalue()

    @staticmethod
    def t5_to_csv(report: T5CommissionReconciliationResponse) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(
            [
                "Insurer",
                "Policy",
                "Due Date",
                "Endorsement ID",
                "Expected (KES)",
                "Earned (KES)",
                "Adjustments (KES)",
                "Overpaid (KES)",
                "Allocated (KES)",
                "Withholding (KES)",
                "Other Deductions (KES)",
                "Outstanding (KES)",
                "Days Overdue",
            ]
        )
        for r in report.rows:
            w.writerow(
                [
                    r.insurer_name,
                    r.policy_number,
                    r.due_date.isoformat(),
                    str(r.endorsement_id or ""),
                    str(r.expected_amount),
                    str(r.earned_amount),
                    str(r.adjustments_net),
                    str(r.overpaid_amount),
                    str(r.allocated_amount),
                    str(r.withholding_tax),
                    str(r.other_deductions),
                    str(r.outstanding_amount),
                    str(r.days_overdue),
                ]
            )
        return buf.getvalue()
