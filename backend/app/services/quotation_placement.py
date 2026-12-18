"""Phase 5 service: quotations, immutable revisions, direct & converted placements, T1 production, and T7 conversion."""

import csv
import html
import io
import uuid
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from app.models import (
    Client,
    ClientStatus,
    Document,
    DocumentEntityType,
    DocumentType,
    Insurer,
    PlacementEntryPath,
    PlacementRequest,
    PlacementStatus,
    Policy,
    PolicyStatus,
    PolicyTerm,
    PolicyTermStatus,
    Product,
    QuotationOpportunity,
    QuotationRevision,
    QuotationSourceType,
    QuotationStatus,
    RiskNote,
    RiskNoteStatus,
    TransactionType,
    User,
    UserRole,
    WorkQueueCategory,
    WorkQueueItem,
    WorkQueueStatus,
    get_datetime_utc,
    get_nairobi_today,
)
from app.services.agency_profile import (
    AgencyProfileService,
    generate_prefixed_reference,
)
from app.services.client_intake import (
    ClientIntakeService,
    ClientIntakeValidationError,
)
from app.services.policy import generate_risk_note_number
from app.services.policy_term import PolicyTermService


class QuotationError(Exception):
    """Base error for quotation and placement workflows."""


class QuotationNotFoundError(QuotationError):
    """Raised when an opportunity, revision, or placement is not found."""


class QuotationValidationError(QuotationError):
    """Raised when quotation/placement rules or KYC gates are violated."""


class QuotationOpportunityCreate(BaseModel):
    client_id: uuid.UUID
    title: str
    due_date: date | None = None


class QuotationRevisionCreate(BaseModel):
    source_type: QuotationSourceType
    insurer_id: uuid.UUID
    product_id: uuid.UUID
    external_reference: str | None = None
    evidence_document_id: uuid.UUID | None = None
    premium_calculation_id: uuid.UUID | None = None
    sum_insured: Decimal | None = None
    net_premium: Decimal | None = None
    taxes_total: Decimal | None = None
    total_premium: Decimal
    is_inclusive_external: bool = False
    valid_until: date | None = None
    terms_snapshot: dict[str, Any] = Field(default_factory=dict)
    override_reason: str | None = None
    supersedes_revision_id: uuid.UUID | None = None


class ConvertQuoteToPlacementRequest(BaseModel):
    coverage_start: date
    coverage_end: date
    client_instruction_note: str | None = None


class DirectPlacementCreate(BaseModel):
    client_id: uuid.UUID
    product_id: uuid.UUID
    coverage_start: date
    coverage_end: date
    sum_insured: Decimal | None = None
    net_premium: Decimal | None = None
    taxes_total: Decimal | None = None
    total_premium: Decimal
    is_inclusive_external: bool = False
    agreed_cover: dict[str, Any] = Field(default_factory=dict)
    client_instruction_note: str | None = None


class ConfirmPlacementRequest(BaseModel):
    carrier_policy_number: str | None = None
    carrier_confirmation_document_id: uuid.UUID | None = None
    issue_risk_note: bool = True


class T1BusinessProductionRow(BaseModel):
    term_id: uuid.UUID
    policy_id: uuid.UUID
    policy_number: str
    client_id: uuid.UUID
    client_name: str
    insurer_name: str | None = None
    product_name: str | None = None
    source_type: str
    coverage_start: date
    coverage_end: date
    net_premium: Decimal | None = None
    total_premium: Decimal | None = None


class T1BusinessProductionResponse(BaseModel):
    period_start: date | None = None
    period_end: date | None = None
    transaction_count: int
    total_premium: Decimal
    rows: list[T1BusinessProductionRow] = Field(default_factory=list)


class T7QuotationConversionRow(BaseModel):
    opportunity_id: uuid.UUID
    opportunity_number: str
    client_id: uuid.UUID
    client_name: str
    title: str
    status: str
    revision_count: int
    accepted_revision_id: uuid.UUID | None = None
    placement_id: uuid.UUID | None = None
    confirmed_policy_id: uuid.UUID | None = None


class T7QuotationConversionResponse(BaseModel):
    total_opportunities: int
    accepted_count: int
    placed_count: int
    lost_count: int
    open_count: int
    rows: list[T7QuotationConversionRow] = Field(default_factory=list)


def _q2(val: Decimal | None) -> Decimal | None:
    if val is None:
        return None
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _validate_pricing_reconciliation(
    *,
    net_premium: Decimal | None,
    taxes_total: Decimal | None,
    total_premium: Decimal,
    is_inclusive_external: bool,
) -> None:
    """Block unreconciled itemised issuance; preserve inclusive external totals without duplicating levies."""
    q_total = _q2(total_premium)
    assert q_total is not None
    if q_total < Decimal("0.00"):
        raise QuotationValidationError("total_premium cannot be negative.")
    if is_inclusive_external:
        return
    if net_premium is not None and taxes_total is not None:
        reconciled = (_q2(net_premium) or Decimal("0.00")) + (
            _q2(taxes_total) or Decimal("0.00")
        )
        if reconciled != q_total:
            raise QuotationValidationError(
                f"Unreconciled itemisation: net_premium ({net_premium}) + taxes_total ({taxes_total}) "
                f"!= total_premium ({total_premium})."
            )


class QuotationPlacementService:
    """Owns quotations, immutable revisions, direct/converted placements, T1 and T7 reports."""

    @staticmethod
    def create_opportunity(
        *,
        session: Session,
        req: QuotationOpportunityCreate,
        actor: User,
    ) -> QuotationOpportunity:
        client = session.get(Client, req.client_id)
        if not client or client.deleted_at is not None:
            raise QuotationNotFoundError("Client not found.")
        prefix = AgencyProfileService.get_prefix(session, "quotation_prefix", "QT")
        opp = QuotationOpportunity(
            opportunity_number=generate_prefixed_reference(prefix, 8),
            client_id=req.client_id,
            owner_id=actor.id,
            title=req.title.strip(),
            status=QuotationStatus.OPEN,
        )
        session.add(opp)
        session.flush()

        # Feed undecided quote into shared work queue
        session.add(
            WorkQueueItem(
                category=WorkQueueCategory.QUOTATION_DECISION,
                status=WorkQueueStatus.OPEN,
                client_id=req.client_id,
                owner_id=actor.id,
                next_action=f"Follow up on quotation {opp.opportunity_number}: {opp.title}",
                due_date=req.due_date or (get_nairobi_today() + timedelta(days=7)),
                source_entity_type="QuotationOpportunity",
                source_entity_id=opp.id,
                reassignment_history=[],
            )
        )
        session.commit()
        session.refresh(opp)
        return opp

    @staticmethod
    def add_revision(
        *,
        session: Session,
        opportunity_id: uuid.UUID,
        req: QuotationRevisionCreate,
        actor: User,
    ) -> QuotationRevision:
        opp = session.get(QuotationOpportunity, opportunity_id)
        if not opp or opp.deleted_at is not None:
            raise QuotationNotFoundError("Quotation opportunity not found.")
        product = session.get(Product, req.product_id)
        if not product or product.deleted_at is not None:
            raise QuotationNotFoundError("Product not found.")
        insurer = session.get(Insurer, req.insurer_id)
        if not insurer or insurer.deleted_at is not None:
            raise QuotationNotFoundError("Insurer not found.")

        if req.source_type == QuotationSourceType.NEGOTIATED_OVERRIDE:
            if not (req.override_reason or "").strip():
                raise QuotationValidationError("Negotiated override requires a reason.")
            if req.evidence_document_id is None:
                raise QuotationValidationError(
                    "Negotiated override requires supporting evidence_document_id."
                )

        if req.evidence_document_id is not None:
            if session.get(Document, req.evidence_document_id) is None:
                raise QuotationNotFoundError("Evidence document not found.")

        _validate_pricing_reconciliation(
            net_premium=req.net_premium,
            taxes_total=req.taxes_total,
            total_premium=req.total_premium,
            is_inclusive_external=req.is_inclusive_external,
        )

        existing_revs = list(
            session.exec(
                select(QuotationRevision).where(
                    QuotationRevision.opportunity_id == opportunity_id,
                    col(QuotationRevision.deleted_at).is_(None),
                )
            ).all()
        )
        next_num = max((r.revision_number for r in existing_revs), default=0) + 1

        rev = QuotationRevision(
            opportunity_id=opportunity_id,
            revision_number=next_num,
            source_type=req.source_type,
            insurer_id=req.insurer_id,
            product_id=req.product_id,
            external_reference=req.external_reference,
            evidence_document_id=req.evidence_document_id,
            premium_calculation_id=req.premium_calculation_id,
            sum_insured=_q2(req.sum_insured),
            net_premium=_q2(req.net_premium),
            taxes_total=_q2(req.taxes_total),
            total_premium=_q2(req.total_premium) or Decimal("0.00"),
            is_inclusive_external=req.is_inclusive_external,
            valid_until=req.valid_until,
            terms_snapshot=req.terms_snapshot,
            override_reason=req.override_reason,
        )
        session.add(rev)
        session.flush()

        # If superseding a prior revision (e.g. valuation change), mark old revision superseded and invalidate prior acceptance
        if req.supersedes_revision_id is not None:
            old_rev = session.get(QuotationRevision, req.supersedes_revision_id)
            if old_rev and old_rev.opportunity_id == opportunity_id:
                old_rev.superseded_by_revision_id = rev.id
                old_rev.is_accepted = False
                old_rev.accepted_at = None
                old_rev.accepted_by_id = None
                session.add(old_rev)
                if opp.accepted_revision_id == old_rev.id:
                    opp.accepted_revision_id = None
                    opp.status = QuotationStatus.OPEN
                    session.add(opp)

        session.commit()
        session.refresh(rev)
        return rev

    @staticmethod
    def list_revisions(
        *, session: Session, opportunity_id: uuid.UUID
    ) -> list[QuotationRevision]:
        return list(
            session.exec(
                select(QuotationRevision)
                .where(
                    QuotationRevision.opportunity_id == opportunity_id,
                    col(QuotationRevision.deleted_at).is_(None),
                )
                .order_by(QuotationRevision.revision_number)  # type: ignore[arg-type]
            ).all()
        )

    @staticmethod
    def accept_revision(
        *,
        session: Session,
        opportunity_id: uuid.UUID,
        revision_id: uuid.UUID,
        actor: User,
        as_of: date | None = None,
    ) -> QuotationRevision:
        opp = session.get(QuotationOpportunity, opportunity_id)
        if not opp or opp.deleted_at is not None:
            raise QuotationNotFoundError("Quotation opportunity not found.")
        rev = session.get(QuotationRevision, revision_id)
        if (
            not rev
            or rev.opportunity_id != opportunity_id
            or rev.deleted_at is not None
        ):
            raise QuotationNotFoundError("Quotation revision not found.")

        if opp.status in (QuotationStatus.PLACED, QuotationStatus.LOST):
            raise QuotationValidationError(
                f"Cannot accept a revision on a '{opp.status.value}' quotation opportunity."
            )
        if rev.superseded_by_revision_id is not None:
            raise QuotationValidationError(
                "Cannot accept a superseded quotation revision. Accept the latest revision instead."
            )
        today = as_of or get_nairobi_today()
        if rev.valid_until is not None and rev.valid_until < today:
            raise QuotationValidationError(
                f"Quotation revision expired on {rev.valid_until.isoformat()}. Reconfirmation required."
            )

        # Clear any previously accepted revision on this opportunity
        for other in session.exec(
            select(QuotationRevision).where(
                QuotationRevision.opportunity_id == opportunity_id,
                QuotationRevision.is_accepted.is_(True),  # type: ignore[attr-defined]
            )
        ).all():
            other.is_accepted = False
            session.add(other)

        rev.is_accepted = True
        rev.accepted_at = get_datetime_utc()
        rev.accepted_by_id = actor.id
        opp.accepted_revision_id = rev.id
        opp.status = QuotationStatus.ACCEPTED
        opp.updated_at = get_datetime_utc()
        session.add(rev)
        session.add(opp)
        session.commit()
        session.refresh(rev)
        return rev

    @staticmethod
    def render_quotation_html(
        *, session: Session, opportunity_id: uuid.UUID, revision_id: uuid.UUID
    ) -> str:
        """Render a branded HTML quotation using AgencyProfile (no HealthWatch defaults)."""
        opp = session.get(QuotationOpportunity, opportunity_id)
        rev = session.get(QuotationRevision, revision_id)
        if not opp or not rev or rev.opportunity_id != opportunity_id:
            raise QuotationNotFoundError("Quotation revision not found.")
        client = session.get(Client, opp.client_id)
        insurer = session.get(Insurer, rev.insurer_id)
        product = session.get(Product, rev.product_id)
        agency = AgencyProfileService.to_document_snapshot(
            AgencyProfileService.get_profile(session)
        )
        agency_name = html.escape(str(agency.get("agency_name", "Insurance Agency")))
        client_name = html.escape(client.name if client else "Client")
        insurer_name = html.escape(insurer.name if insurer else "Insurer")
        product_name = html.escape(product.name if product else "Product")
        return (
            "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'>"
            f"<title>Quotation {html.escape(opp.opportunity_number)} Rev {rev.revision_number}</title>"
            "</head><body>"
            f"<header><h1>{agency_name}</h1><p>Quotation {html.escape(opp.opportunity_number)} · Revision {rev.revision_number}</p></header>"
            f"<section><p><strong>Client:</strong> {client_name}</p>"
            f"<p><strong>Insurer:</strong> {insurer_name}</p>"
            f"<p><strong>Product:</strong> {product_name}</p>"
            f"<p><strong>Source:</strong> {html.escape(rev.source_type.value)}</p>"
            f"<p><strong>Total Premium:</strong> KES {rev.total_premium:,.2f}</p>"
            f"<p><strong>Valid Until:</strong> {rev.valid_until.isoformat() if rev.valid_until else 'Confirm before binding'}</p>"
            "</section></body></html>"
        )

    @staticmethod
    def convert_accepted_to_placement(
        *,
        session: Session,
        opportunity_id: uuid.UUID,
        req: ConvertQuoteToPlacementRequest,
        checked_revision_id: uuid.UUID | None,
        actor: User,
    ) -> PlacementRequest:
        opp = session.get(
            QuotationOpportunity,
            opportunity_id,
            with_for_update=True,
            populate_existing=True,
        )
        if not opp or opp.deleted_at is not None:
            raise QuotationNotFoundError("Quotation opportunity not found.")
        if opp.accepted_revision_id is None:
            raise QuotationValidationError(
                "Accept a quotation revision before converting to a placement request."
            )
        if opp.accepted_revision_id != checked_revision_id:
            raise QuotationValidationError(
                "Accepted revision changed. Refresh before converting."
            )
        rev = session.get(QuotationRevision, opp.accepted_revision_id)
        if not rev or rev.superseded_by_revision_id is not None:
            raise QuotationValidationError(
                "Accepted revision is no longer current. Accept the latest revision."
            )
        today = get_nairobi_today()
        if rev.valid_until is not None and rev.valid_until < today:
            raise QuotationValidationError(
                f"Accepted quotation revision expired on {rev.valid_until.isoformat()}. Reconfirmation required."
            )
        existing_plc = session.exec(
            select(PlacementRequest).where(
                PlacementRequest.quotation_opportunity_id == opp.id,
                PlacementRequest.quotation_revision_id == rev.id,
                col(PlacementRequest.deleted_at).is_(None),
                PlacementRequest.status != PlacementStatus.CANCELLED,
            )
        ).first()
        if existing_plc is not None:
            return existing_plc
        if req.coverage_end < req.coverage_start:
            raise QuotationValidationError(
                "coverage_end cannot be earlier than coverage_start."
            )

        placement = PlacementRequest(
            internal_reference=f"PLC-{uuid.uuid4().hex[:8].upper()}",
            entry_path=PlacementEntryPath.FROM_QUOTATION,
            client_id=opp.client_id,
            insurer_id=rev.insurer_id,
            product_id=rev.product_id,
            quotation_opportunity_id=opp.id,
            quotation_revision_id=rev.id,
            status=PlacementStatus.CLIENT_INSTRUCTED,
            coverage_start=req.coverage_start,
            coverage_end=req.coverage_end,
            sum_insured=rev.sum_insured,
            net_premium=rev.net_premium,
            total_premium=rev.total_premium,
            is_inclusive_external=rev.is_inclusive_external,
            agreed_cover=dict(rev.terms_snapshot or {}),
            client_instruction_recorded_at=get_datetime_utc(),
            client_instruction_note=req.client_instruction_note,
            owner_id=actor.id,
        )
        session.add(placement)
        session.flush()

        session.add(
            WorkQueueItem(
                category=WorkQueueCategory.PLACEMENT_CONFIRMATION,
                status=WorkQueueStatus.OPEN,
                client_id=opp.client_id,
                insurer_id=rev.insurer_id,
                product_id=rev.product_id,
                owner_id=actor.id,
                next_action=f"Await carrier confirmation for placement {placement.internal_reference}",
                due_date=req.coverage_start,
                source_entity_type="PlacementRequest",
                source_entity_id=placement.id,
                reassignment_history=[],
            )
        )
        session.commit()
        session.refresh(placement)
        return placement

    @staticmethod
    def create_direct_placement(
        *,
        session: Session,
        req: DirectPlacementCreate,
        actor: User,
    ) -> PlacementRequest:
        """Create a direct placement request without quotation history."""
        client = session.get(Client, req.client_id)
        if not client or client.deleted_at is not None:
            raise QuotationNotFoundError("Client not found.")
        product = session.get(Product, req.product_id)
        if not product or product.deleted_at is not None:
            raise QuotationNotFoundError("Product not found.")
        if req.coverage_end < req.coverage_start:
            raise QuotationValidationError(
                "coverage_end cannot be earlier than coverage_start."
            )

        _validate_pricing_reconciliation(
            net_premium=req.net_premium,
            taxes_total=req.taxes_total,
            total_premium=req.total_premium,
            is_inclusive_external=req.is_inclusive_external,
        )

        if not (req.client_instruction_note or "").strip():
            raise QuotationValidationError(
                "Record the client's direct placement instructions."
            )
        placement = PlacementRequest(
            internal_reference=f"PLC-{uuid.uuid4().hex[:8].upper()}",
            entry_path=PlacementEntryPath.DIRECT,
            client_id=req.client_id,
            insurer_id=product.insurer_id,
            product_id=product.id,
            status=PlacementStatus.CLIENT_INSTRUCTED,
            coverage_start=req.coverage_start,
            coverage_end=req.coverage_end,
            sum_insured=_q2(req.sum_insured),
            net_premium=_q2(req.net_premium),
            total_premium=_q2(req.total_premium) or Decimal("0.00"),
            is_inclusive_external=req.is_inclusive_external,
            agreed_cover=req.agreed_cover,
            client_instruction_recorded_at=get_datetime_utc(),
            client_instruction_note=req.client_instruction_note,
            owner_id=actor.id,
        )
        session.add(placement)
        session.flush()

        session.add(
            WorkQueueItem(
                category=WorkQueueCategory.PLACEMENT_CONFIRMATION,
                status=WorkQueueStatus.OPEN,
                client_id=req.client_id,
                insurer_id=product.insurer_id,
                product_id=product.id,
                owner_id=actor.id,
                next_action=f"Submit and confirm direct placement {placement.internal_reference}",
                due_date=req.coverage_start,
                source_entity_type="PlacementRequest",
                source_entity_id=placement.id,
                reassignment_history=[],
            )
        )
        session.commit()
        session.refresh(placement)
        return placement

    @staticmethod
    def submit_placement_to_carrier(
        *, session: Session, placement_id: uuid.UUID
    ) -> PlacementRequest:
        placement = session.get(
            PlacementRequest, placement_id, with_for_update=True, populate_existing=True
        )
        if not placement or placement.deleted_at is not None:
            raise QuotationNotFoundError("Placement request not found.")
        if placement.status != PlacementStatus.CLIENT_INSTRUCTED:
            return placement
        placement.status = PlacementStatus.SUBMITTED_TO_CARRIER
        placement.submitted_to_carrier_at = get_datetime_utc()
        placement.updated_at = get_datetime_utc()
        session.add(placement)
        session.commit()
        session.refresh(placement)
        return placement

    @staticmethod
    def list_opportunities(
        *,
        session: Session,
        client_id: uuid.UUID | None = None,
        status: QuotationStatus | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[QuotationOpportunity]:
        stmt = select(QuotationOpportunity).where(
            col(QuotationOpportunity.deleted_at).is_(None)
        )
        if client_id:
            stmt = stmt.where(QuotationOpportunity.client_id == client_id)
        if status:
            stmt = stmt.where(QuotationOpportunity.status == status)
        return list(
            session.exec(
                stmt.order_by(QuotationOpportunity.created_at.desc())  # type: ignore[attr-defined]
                .offset(skip)
                .limit(limit)
            ).all()
        )

    @staticmethod
    def list_placements(
        *,
        session: Session,
        client_id: uuid.UUID | None = None,
        status: PlacementStatus | None = None,
        skip: int = 0,
        limit: int = 100,
        include_medical: bool = True,
    ) -> list[PlacementRequest]:
        stmt = select(PlacementRequest).where(
            col(PlacementRequest.deleted_at).is_(None)
        )
        if not include_medical:
            stmt = stmt.join(
                Product, col(PlacementRequest.product_id) == Product.id
            ).where(~col(Product.class_of_insurance).ilike("%medical%"))
        if client_id:
            stmt = stmt.where(PlacementRequest.client_id == client_id)
        if status:
            stmt = stmt.where(PlacementRequest.status == status)
        return list(
            session.exec(
                stmt.order_by(PlacementRequest.created_at.desc())  # type: ignore[attr-defined]
                .offset(skip)
                .limit(limit)
            ).all()
        )

    @staticmethod
    def confirm_placement(
        *,
        session: Session,
        placement_id: uuid.UUID,
        req: ConfirmPlacementRequest,
        actor: User,
    ) -> PlacementRequest:
        """Confirm placement once -> establishes Policy, confirmed PolicyTerm, and applicable Risk Note."""
        placement = session.get(
            PlacementRequest, placement_id, with_for_update=True, populate_existing=True
        )
        if not placement or placement.deleted_at is not None:
            raise QuotationNotFoundError("Placement request not found.")

        # Idempotent replay
        if (
            placement.status == PlacementStatus.CONFIRMED
            and placement.confirmed_policy_id
        ):
            return placement

        if (
            placement.status != PlacementStatus.SUBMITTED_TO_CARRIER
            or not placement.client_instruction_recorded_at
            or not placement.submitted_to_carrier_at
        ):
            raise QuotationValidationError(
                "Record instructions and submit to the carrier before confirming."
            )
        if not req.carrier_confirmation_document_id:
            raise QuotationValidationError("Attach the carrier schedule or cover note.")
        evidence = session.get(
            Document, req.carrier_confirmation_document_id, with_for_update=True
        )
        if (
            not evidence
            or evidence.entity_type != DocumentEntityType.CLIENT
            or evidence.entity_id != placement.client_id
            or evidence.document_type
            not in (DocumentType.POLICY_SCHEDULE, DocumentType.COVER_NOTE)
            or (evidence.doc_metadata or {}).get("placement_id") != str(placement.id)
        ):
            raise QuotationValidationError(
                "Confirmation evidence must belong to this client and placement."
            )
        if placement.quotation_revision_id:
            revision = session.get(
                QuotationRevision, placement.quotation_revision_id, with_for_update=True
            )
            if (
                not revision
                or not revision.is_accepted
                or revision.superseded_by_revision_id
                or (revision.valid_until and revision.valid_until < get_nairobi_today())
            ):
                raise QuotationValidationError(
                    "Reconfirm the current quotation before binding."
                )
        # Enforce Phase 2 promotion/KRA PIN + KYC placement gate!
        client_rec = session.get(Client, placement.client_id)
        if not client_rec or client_rec.deleted_at is not None:
            raise QuotationNotFoundError("Client not found for placement.")
        if client_rec.status == ClientStatus.ENQUIRY or not (
            client_rec.kra_pin and client_rec.kra_pin.strip()
        ):
            raise QuotationValidationError(
                "Client must be active with a valid KRA PIN before confirming placement."
            )
        try:
            ClientIntakeService.assert_action_allowed(
                session=session,
                client_id=placement.client_id,
                action="placement",
            )
        except ClientIntakeValidationError as exc:
            raise QuotationValidationError(str(exc)) from exc

        product = session.get(Product, placement.product_id)
        if not product:
            raise QuotationNotFoundError("Product not found.")

        if product.is_medical and not (
            actor.is_superuser
            or actor.role == UserRole.ADMIN
            or actor.can_access_medical
        ):
            raise QuotationValidationError("Medical permission required.")
        pol_number = (
            req.carrier_policy_number.strip()
            if req.carrier_policy_number and req.carrier_policy_number.strip()
            else placement.internal_reference
        )
        policy = Policy(
            policy_number=pol_number,
            internal_reference=placement.internal_reference,
            client_id=placement.client_id,
            product_id=placement.product_id,
            status=PolicyStatus.ACTIVE,
            inception_date=placement.coverage_start,
        )
        session.add(policy)
        session.flush()

        # Issue Risk Note ONLY for slip-based lines (never medical!)
        is_medical = product.is_medical
        risk_note_id: uuid.UUID | None = None
        if req.issue_risk_note and not is_medical:
            rn = RiskNote(
                risk_note_number=generate_risk_note_number(session),
                policy_id=policy.id,
                transaction_type=TransactionType.NEW_BUSINESS,
                status=RiskNoteStatus.ISSUED,
                effective_date=placement.coverage_start,
                coverage_start=placement.coverage_start,
                coverage_end=placement.coverage_end,
                net_premium=placement.net_premium or placement.total_premium,
                total_amount=placement.total_premium,
                cover_snapshot=placement.agreed_cover,
                created_by_id=actor.id,
            )
            session.add(rn)
            session.flush()
            risk_note_id = rn.id

        term = PolicyTermService.register_term(
            session=session,
            policy_id=policy.id,
            coverage_start=placement.coverage_start,
            coverage_end=placement.coverage_end,
            sum_insured=placement.sum_insured,
            net_premium=placement.net_premium,
            total_premium=placement.total_premium,
            agreed_cover=placement.agreed_cover,
            source_type="placement",
            source_reference=f"plc:{placement.id}",
            risk_note_id=risk_note_id,
            evidence_document_id=req.carrier_confirmation_document_id,
            status=PolicyTermStatus.CONFIRMED,
            actor=actor,
            commit=False,
        )

        placement.status = PlacementStatus.CONFIRMED
        placement.carrier_policy_number = pol_number
        placement.carrier_confirmation_document_id = (
            req.carrier_confirmation_document_id
        )
        placement.confirmed_policy_id = policy.id
        placement.confirmed_term_id = term.id
        placement.updated_at = get_datetime_utc()
        session.add(placement)

        if placement.quotation_opportunity_id:
            opp = session.get(QuotationOpportunity, placement.quotation_opportunity_id)
            if opp:
                opp.status = QuotationStatus.PLACED
                opp.updated_at = get_datetime_utc()
                session.add(opp)

        session.commit()
        session.refresh(placement)
        return placement

    # ==========================================
    # Standard Reports T1 & T7
    # ==========================================

    @staticmethod
    def generate_t1_business_production(
        *,
        session: Session,
        period_start: date | None = None,
        period_end: date | None = None,
        insurer_id: uuid.UUID | None = None,
        product_id: uuid.UUID | None = None,
    ) -> T1BusinessProductionResponse:
        """T1 Business Production: confirmed new business and renewal terms; excludes unconfirmed placements and takeovers."""
        terms = list(
            session.exec(
                select(PolicyTerm).where(
                    col(PolicyTerm.deleted_at).is_(None),
                    PolicyTerm.status == PolicyTermStatus.CONFIRMED,
                    PolicyTerm.source_type.in_(["placement", "renewal", "endorsement"]),  # type: ignore[attr-defined]
                )
            ).all()
        )
        rows: list[T1BusinessProductionRow] = []
        total_prem = Decimal("0.00")

        for term in terms:
            if period_start and term.coverage_start < period_start:
                continue
            if period_end and term.coverage_start > period_end:
                continue
            pol = session.get(Policy, term.policy_id)
            if not pol or pol.deleted_at is not None:
                continue
            prod = session.get(Product, pol.product_id) if pol.product_id else None
            if product_id and pol.product_id != product_id:
                continue
            if insurer_id and (prod is None or prod.insurer_id != insurer_id):
                continue

            cl = session.get(Client, pol.client_id)
            ins = (
                session.get(Insurer, prod.insurer_id)
                if prod and prod.insurer_id
                else None
            )
            if term.total_premium is not None:
                total_prem += term.total_premium

            rows.append(
                T1BusinessProductionRow(
                    term_id=term.id,
                    policy_id=pol.id,
                    policy_number=pol.policy_number,
                    client_id=pol.client_id,
                    client_name=cl.name if cl else "Unknown",
                    insurer_name=ins.name if ins else None,
                    product_name=prod.name if prod else None,
                    source_type=term.source_type,
                    coverage_start=term.coverage_start,
                    coverage_end=term.coverage_end,
                    net_premium=term.net_premium,
                    total_premium=term.total_premium,
                )
            )

        return T1BusinessProductionResponse(
            period_start=period_start,
            period_end=period_end,
            transaction_count=len(rows),
            total_premium=_q2(total_prem) or Decimal("0.00"),
            rows=rows,
        )

    @staticmethod
    def generate_t7_quotation_conversion(
        *,
        session: Session,
        owner_id: uuid.UUID | None = None,
        status: QuotationStatus | None = None,
    ) -> T7QuotationConversionResponse:
        """T7 Quotation Conversion: counts each opportunity once regardless of revisions, excluding direct placements."""
        stmt = select(QuotationOpportunity).where(
            col(QuotationOpportunity.deleted_at).is_(None)
        )
        if owner_id:
            stmt = stmt.where(QuotationOpportunity.owner_id == owner_id)
        if status:
            stmt = stmt.where(QuotationOpportunity.status == status)
        opps = list(session.exec(stmt).all())

        rows: list[T7QuotationConversionRow] = []
        accepted = placed = lost = open_cnt = 0
        for opp in opps:
            revs = list(
                session.exec(
                    select(QuotationRevision).where(
                        QuotationRevision.opportunity_id == opp.id,
                        col(QuotationRevision.deleted_at).is_(None),
                    )
                ).all()
            )
            plc = session.exec(
                select(PlacementRequest).where(
                    PlacementRequest.quotation_opportunity_id == opp.id,
                    col(PlacementRequest.deleted_at).is_(None),
                )
            ).first()
            cl = session.get(Client, opp.client_id)

            if opp.status == QuotationStatus.PLACED:
                placed += 1
            elif opp.status == QuotationStatus.ACCEPTED:
                accepted += 1
            elif opp.status == QuotationStatus.LOST:
                lost += 1
            else:
                open_cnt += 1

            rows.append(
                T7QuotationConversionRow(
                    opportunity_id=opp.id,
                    opportunity_number=opp.opportunity_number,
                    client_id=opp.client_id,
                    client_name=cl.name if cl else "Unknown",
                    title=opp.title,
                    status=opp.status.value,
                    revision_count=len(revs),
                    accepted_revision_id=opp.accepted_revision_id,
                    placement_id=plc.id if plc else None,
                    confirmed_policy_id=plc.confirmed_policy_id if plc else None,
                )
            )

        return T7QuotationConversionResponse(
            total_opportunities=len(rows),
            accepted_count=accepted,
            placed_count=placed,
            lost_count=lost,
            open_count=open_cnt,
            rows=rows,
        )

    @staticmethod
    def t1_to_csv(report: T1BusinessProductionResponse) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Policy Number",
                "Client",
                "Insurer",
                "Product",
                "Transaction Type",
                "Coverage Start",
                "Coverage End",
                "Net Premium (KES)",
                "Total Premium (KES)",
            ]
        )
        for r in report.rows:
            writer.writerow(
                [
                    r.policy_number,
                    r.client_name,
                    r.insurer_name or "",
                    r.product_name or "",
                    r.source_type,
                    r.coverage_start.isoformat(),
                    r.coverage_end.isoformat(),
                    str(r.net_premium) if r.net_premium is not None else "",
                    str(r.total_premium) if r.total_premium is not None else "",
                ]
            )
        return buf.getvalue()

    @staticmethod
    def t7_to_csv(report: T7QuotationConversionResponse) -> str:
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "Opportunity Number",
                "Client",
                "Title",
                "Status",
                "Revision Count",
                "Confirmed Policy ID",
            ]
        )
        for r in report.rows:
            writer.writerow(
                [
                    r.opportunity_number,
                    r.client_name,
                    r.title,
                    r.status,
                    str(r.revision_count),
                    str(r.confirmed_policy_id) if r.confirmed_policy_id else "",
                ]
            )
        return buf.getvalue()
