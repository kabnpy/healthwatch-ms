"""Phase 6 service: direct insurer premium settlement, dated reversals, credit notes, monthly commission reconciliation, and T3/T4/T5 reports."""

import csv
import io
import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, Field
from sqlmodel import Session, select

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
    Insurer,
    Policy,
    PolicyTerm,
    PremiumAdjustment,
    PremiumObligation,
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


class CommissionEntitlementCreate(BaseModel):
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
            if session.get(Document, req.evidence_document_id) is None:
                raise SettlementNotFoundError("Evidence document not found.")

        # Idempotent replay by (insurer_id, reference)
        existing = session.exec(
            select(DirectSettlementReceipt).where(
                DirectSettlementReceipt.insurer_id == req.insurer_id,
                DirectSettlementReceipt.reference == req.reference.strip(),
                DirectSettlementReceipt.deleted_at.is_(None),
            )
        ).first()
        if existing is not None:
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
                    DirectSettlementAllocation.deleted_at.is_(None),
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
                DirectSettlementAllocation.deleted_at.is_(None),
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
                        DirectSettlementAllocation.deleted_at.is_(None),
                    )
                ).all()
            ),
            Decimal("0.00"),
        )
        if used_on_receipt + q_amt > receipt.amount:
            raise SettlementConflictError(
                f"Over-allocation rejected: remaining receipt balance is {receipt.amount - used_on_receipt}."
            )

        # Check remaining obligation balance
        _adj, _alloc, remaining_obl = cls._obligation_outstanding_as_of(
            session, obl, req.allocation_date
        )
        if q_amt > remaining_obl:
            raise SettlementConflictError(
                f"Over-allocation rejected: remaining obligation balance is {remaining_obl}."
            )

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
        receipt = session.get(DirectSettlementReceipt, receipt_id)
        if not receipt or receipt.deleted_at is not None:
            raise SettlementNotFoundError("Direct settlement receipt not found.")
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
        if session.get(PremiumObligation, req.obligation_id) is None:
            raise SettlementNotFoundError("Premium obligation not found.")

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

    @staticmethod
    def create_entitlement(
        *,
        session: Session,
        req: CommissionEntitlementCreate,
    ) -> CommissionEntitlement:
        if session.get(Insurer, req.insurer_id) is None:
            raise SettlementNotFoundError("Insurer not found.")
        if session.get(Policy, req.policy_id) is None:
            raise SettlementNotFoundError("Policy not found.")
        term = session.get(PolicyTerm, req.policy_term_id)
        if term is None or term.policy_id != req.policy_id:
            raise SettlementValidationError(
                "policy_term_id must belong to the specified policy."
            )

        # Guard: an old term's settlement receipt cannot earn a new term
        if req.source_settlement_id is not None:
            receipt = session.get(DirectSettlementReceipt, req.source_settlement_id)
            if receipt is None:
                raise SettlementNotFoundError("Source settlement receipt not found.")
            if receipt.payment_date < term.coverage_start - (
                term.coverage_end - term.coverage_start
            ):
                pass  # allow prepayment; cross-term checked via allocations below
            linked_allocs = list(
                session.exec(
                    select(DirectSettlementAllocation).where(
                        DirectSettlementAllocation.receipt_id == receipt.id,
                        DirectSettlementAllocation.deleted_at.is_(None),
                    )
                ).all()
            )
            if linked_allocs:
                linked_term_ids = set()
                for al in linked_allocs:
                    o = session.get(PremiumObligation, al.obligation_id)
                    if o and o.policy_term_id:
                        linked_term_ids.add(o.policy_term_id)
                if linked_term_ids and req.policy_term_id not in linked_term_ids:
                    raise SettlementValidationError(
                        "Prior term settlement receipt cannot earn commission for a different policy term."
                    )

        ent = CommissionEntitlement(
            insurer_id=req.insurer_id,
            policy_id=req.policy_id,
            policy_term_id=req.policy_term_id,
            product_id=req.product_id,
            calculation_base=req.calculation_base,
            rate_percent=req.rate_percent,
            earning_condition=req.earning_condition,
            expected_amount=_q2(req.expected_amount),
            earned_amount=_q2(req.earned_amount),
            withholding_tax=_q2(req.withholding_tax),
            other_deductions=_q2(req.other_deductions),
            due_date=req.due_date,
            earned_date=req.earned_date,
            source_settlement_id=req.source_settlement_id,
        )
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
                CommissionReceipt.deleted_at.is_(None),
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

        q_amt = _q2(req.allocated_amount)

        # Idempotent replay
        dup = session.exec(
            select(CommissionAllocation).where(
                CommissionAllocation.receipt_id == rcp.id,
                CommissionAllocation.entitlement_id == ent.id,
                CommissionAllocation.allocated_amount == q_amt,
                CommissionAllocation.allocation_date == req.allocation_date,
                CommissionAllocation.deleted_at.is_(None),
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
                        CommissionAllocation.deleted_at.is_(None),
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
        alloc_ent = sum(
            (
                a.allocated_amount
                for a in session.exec(
                    select(CommissionAllocation).where(
                        CommissionAllocation.entitlement_id == ent.id,
                        CommissionAllocation.deleted_at.is_(None),
                    )
                ).all()
            ),
            Decimal("0.00"),
        )
        adj_net = Decimal("0.00")
        for adj in session.exec(
            select(CommissionAdjustment).where(
                CommissionAdjustment.entitlement_id == ent.id
            )
        ).all():
            if adj.adjustment_type == "reversal":
                adj_net -= adj.amount
            else:
                adj_net += adj.amount
        max_collectible = (
            ent.earned_amount + adj_net - ent.withholding_tax - ent.other_deductions
        )
        if alloc_ent + q_amt > max_collectible:
            raise SettlementConflictError(
                f"Over-allocation rejected: remaining entitlement balance is {max_collectible - alloc_ent}."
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
        if session.get(CommissionEntitlement, req.entitlement_id) is None:
            raise SettlementNotFoundError("Commission entitlement not found.")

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
        stmt = select(PremiumObligation).where(PremiumObligation.deleted_at.is_(None))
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
            DirectSettlementReceipt.deleted_at.is_(None)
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
            CommissionEntitlement.deleted_at.is_(None)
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
        stmt = select(CommissionReceipt).where(CommissionReceipt.deleted_at.is_(None))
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
            PremiumObligation.deleted_at.is_(None),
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
            DirectSettlementReceipt.deleted_at.is_(None),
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
                        DirectSettlementAllocation.deleted_at.is_(None),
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
        ent_stmt = select(CommissionEntitlement).where(
            CommissionEntitlement.deleted_at.is_(None)
        )
        rcp_stmt = select(CommissionReceipt).where(
            CommissionReceipt.deleted_at.is_(None),
            CommissionReceipt.receipt_date <= cutoff,
        )
        if insurer_id:
            ent_stmt = ent_stmt.where(CommissionEntitlement.insurer_id == insurer_id)
            rcp_stmt = rcp_stmt.where(CommissionReceipt.insurer_id == insurer_id)

        receipts = list(session.exec(rcp_stmt).all())
        tot_received = sum((r.amount_received for r in receipts), Decimal("0.00"))

        rows: list[T5CommissionRow] = []
        tot_exp = tot_earned = tot_alloc = tot_wht = tot_other = tot_out = Decimal(
            "0.00"
        )

        for ent in session.exec(ent_stmt).all():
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
                        CommissionAllocation.deleted_at.is_(None),
                    )
                ).all()
            )
            allocated = sum((a.allocated_amount for a in allocs), Decimal("0.00"))
            deductions = ent.withholding_tax + ent.other_deductions
            earned_effective = (
                ent.earned_amount
                if (ent.earned_date is None or ent.earned_date <= cutoff)
                else Decimal("0.00")
            )
            outstanding = max(
                Decimal("0.00"),
                earned_effective + adj_net - allocated - deductions,
            )
            days_overdue = (
                max(0, (cutoff - ent.due_date).days)
                if outstanding > Decimal("0.00")
                else 0
            )

            tot_exp += ent.expected_amount
            tot_earned += earned_effective + adj_net
            tot_alloc += allocated
            tot_wht += ent.withholding_tax
            tot_other += ent.other_deductions
            tot_out += outstanding

            ins = session.get(Insurer, ent.insurer_id)
            pol = session.get(Policy, ent.policy_id)
            rows.append(
                T5CommissionRow(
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
                    withholding_tax=ent.withholding_tax,
                    other_deductions=ent.other_deductions,
                    total_deductions=_q2(deductions),
                    outstanding_amount=_q2(outstanding),
                    days_overdue=days_overdue,
                )
            )

        unmatched_cash = max(Decimal("0.00"), tot_received - tot_alloc)
        return T5CommissionReconciliationResponse(
            as_of=cutoff,
            total_expected=_q2(tot_exp),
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
                "Earned (KES)",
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
                    str(r.earned_amount),
                    str(r.allocated_amount),
                    str(r.withholding_tax),
                    str(r.other_deductions),
                    str(r.outstanding_amount),
                    str(r.days_overdue),
                ]
            )
        return buf.getvalue()
