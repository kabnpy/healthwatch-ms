import logging
import uuid
from collections.abc import Sequence
from datetime import date

from sqlmodel import Session, col, func, select
from sqlmodel.sql.expression import SelectOfScalar

from app.models import (
    Client,
    DirectSettlementAllocation,
    DirectSettlementReceipt,
    DirectSettlementReversal,
    Document,
    DocumentEntityType,
    DocumentType,
    Invitation,
    InvitationCreate,
    Policy,
    PremiumCalculation,
    PremiumObligation,
    Product,
    Renewal,
    RenewalBindCalculation,
    RenewalCreate,
    RenewalDecision,
    RenewalHorizonItem,
    RenewalHorizonResponse,
    RenewalPublic,
    RenewalStatus,
    RenewalTransition,
    RenewalUpdate,
    get_datetime_utc,
    get_nairobi_today,
)
from app.services.policy import PolicyService

logger = logging.getLogger(__name__)


class RenewalError(Exception):
    """Base domain error for Renewal and Invitation operations."""


class RenewalNotFoundError(RenewalError):
    """Raised when a requested renewal, policy, or calculation does not exist."""


class RenewalValidationError(RenewalError):
    """Raised when a renewal invariant or state transition is invalid."""


class RenewalConflictError(RenewalError):
    """Raised on optimistic concurrency version mismatch."""

    def __init__(
        self,
        message: str,
        *,
        current_version: int,
        provided_version: int,
    ) -> None:
        super().__init__(message)
        self.current_version = current_version
        self.provided_version = provided_version


# Valid state machine transitions
ALLOWED_TRANSITIONS: dict[RenewalStatus, set[RenewalStatus]] = {
    RenewalStatus.AWAITING_CARRIER: {
        RenewalStatus.CARRIER_RECEIVED,
        RenewalStatus.CANCELLED,
    },
    RenewalStatus.CARRIER_RECEIVED: {
        RenewalStatus.CLIENT_INVITED,
        RenewalStatus.CANCELLED,
    },
    RenewalStatus.CLIENT_INVITED: {
        RenewalStatus.CHANGES_REQUESTED,
        RenewalStatus.PAID,
        RenewalStatus.CANCELLED,
    },
    RenewalStatus.CHANGES_REQUESTED: {
        RenewalStatus.CLIENT_INVITED,
        RenewalStatus.CANCELLED,
    },
    RenewalStatus.PAID: {
        RenewalStatus.CHANGES_REQUESTED,
        RenewalStatus.COMPLETED,
        RenewalStatus.CANCELLED,
    },
    RenewalStatus.COMPLETED: set(),  # Terminal
    RenewalStatus.CANCELLED: set(),  # Terminal
}

TERMINAL_STATUSES = (RenewalStatus.COMPLETED, RenewalStatus.CANCELLED)


class RenewalService:
    @staticmethod
    def _get_active_renewal_row(
        *, session: Session, renewal_id: uuid.UUID, for_update: bool = False
    ) -> Renewal:
        statement = select(Renewal).where(
            Renewal.id == renewal_id,
            col(Renewal.deleted_at).is_(None),
        )
        if for_update:
            # Refresh cached rows after waiting for another editor to commit.
            statement = statement.with_for_update().execution_options(
                populate_existing=True
            )
        renewal = session.exec(statement).first()
        if not renewal:
            raise RenewalNotFoundError("Renewal not found")
        return renewal

    @staticmethod
    def get_renewal(*, session: Session, renewal_id: uuid.UUID) -> Renewal:
        """Retrieve a non-deleted renewal by ID or raise RenewalNotFoundError."""
        return RenewalService._get_active_renewal_row(
            session=session, renewal_id=renewal_id
        )

    @staticmethod
    def get_active_renewal_by_policy(
        *, session: Session, policy_id: uuid.UUID
    ) -> Renewal | None:
        """Return the active (non-terminal, non-deleted) renewal for a policy, if any."""
        statement = (
            select(Renewal)
            .where(Renewal.policy_id == policy_id)
            .where(col(Renewal.status).notin_(TERMINAL_STATUSES))
            .where(col(Renewal.deleted_at).is_(None))
        )
        return session.exec(statement).first()

    @staticmethod
    def get_in_flight_renewals(
        *, session: Session
    ) -> Sequence[tuple[Renewal, Policy | None, str | None]]:
        """Return all non-terminal, non-deleted renewals with their policy and client name."""
        statement = (
            select(Renewal, Policy, Client.name)
            .join(Policy, Renewal.policy_id == Policy.id, isouter=True)  # type: ignore[arg-type]
            .join(Client, Policy.client_id == Client.id, isouter=True)  # type: ignore[arg-type]
            .where(col(Renewal.deleted_at).is_(None))
            .where(col(Renewal.status).notin_(TERMINAL_STATUSES))
            .order_by(Renewal.renewal_period_start.asc())  # type: ignore[attr-defined]
        )
        return session.exec(statement).all()

    @staticmethod
    def get_horizon(
        *, session: Session, as_of: date | None = None, include_medical: bool = True
    ) -> RenewalHorizonResponse:
        """Compute overdue, 0_30, 31_60, and 61_90 expiration buckets across all active policies."""
        from app.services.policy import policy_service

        excluded = (
            set()
            if include_medical
            else set(
                session.exec(
                    select(Product.id).where(
                        col(Product.class_of_insurance).ilike("%medical%")
                    )
                ).all()
            )
        )
        expirations = [
            proj
            for proj in policy_service.get_active_policy_expirations(
                session=session, as_of=as_of
            )
            if proj.days_left <= 90 and proj.policy.product_id not in excluded
        ]

        policy_ids = [proj.policy.id for proj in expirations]
        renewals_by_policy: dict[uuid.UUID, list[Renewal]] = {}
        if policy_ids:
            renewal_rows = session.exec(
                select(Renewal)
                .where(col(Renewal.policy_id).in_(policy_ids))
                .where(col(Renewal.deleted_at).is_(None))
            ).all()
            for renewal in renewal_rows:
                renewals_by_policy.setdefault(renewal.policy_id, []).append(renewal)

        overdue: list[RenewalHorizonItem] = []
        bucket_0_30: list[RenewalHorizonItem] = []
        bucket_31_60: list[RenewalHorizonItem] = []
        bucket_61_90: list[RenewalHorizonItem] = []

        for proj in expirations:
            active_renewals = renewals_by_policy.get(proj.policy.id, [])
            non_terminal = [
                r for r in active_renewals if r.status not in TERMINAL_STATUSES
            ]
            chosen_renewal = (
                non_terminal[0]
                if non_terminal
                else (active_renewals[0] if active_renewals else None)
            )

            item = RenewalHorizonItem(
                policy_id=proj.policy.id,
                policy_number=proj.policy.policy_number,
                client_id=proj.policy.client_id,
                client_name=proj.client_name,
                coverage_end=proj.coverage_end,
                days_left=proj.days_left,
                policy=PolicyService.to_public(proj.policy, session=session),
                renewal=(
                    RenewalPublic.model_validate(chosen_renewal)
                    if chosen_renewal
                    else None
                ),
            )

            if proj.days_left < 0:
                overdue.append(item)
            elif proj.days_left <= 30:
                bucket_0_30.append(item)
            elif proj.days_left <= 60:
                bucket_31_60.append(item)
            else:
                bucket_61_90.append(item)

        overdue.sort(key=lambda x: x.days_left)
        bucket_0_30.sort(key=lambda x: x.days_left)
        bucket_31_60.sort(key=lambda x: x.days_left)
        bucket_61_90.sort(key=lambda x: x.days_left)

        return RenewalHorizonResponse.model_validate(
            {
                "overdue": overdue,
                "0_30": bucket_0_30,
                "31_60": bucket_31_60,
                "61_90": bucket_61_90,
            }
        )

    @staticmethod
    def _renewals_query(
        policy_id: uuid.UUID | None, status: RenewalStatus | None, include_medical: bool
    ) -> SelectOfScalar[Renewal]:
        statement = select(Renewal).where(col(Renewal.deleted_at).is_(None))
        if not include_medical:
            statement = statement.where(
                col(Renewal.policy_id).not_in(
                    select(Policy.id)
                    .join(Product, col(Policy.product_id) == Product.id)
                    .where(col(Product.class_of_insurance).ilike("%medical%"))
                )
            )
        if policy_id:
            statement = statement.where(Renewal.policy_id == policy_id)
        if status:
            statement = statement.where(Renewal.status == status)
        return statement

    @staticmethod
    def get_renewals(
        *,
        session: Session,
        skip: int = 0,
        limit: int = 100,
        policy_id: uuid.UUID | None = None,
        status: RenewalStatus | None = None,
        include_medical: bool = True,
    ) -> list[Renewal]:
        """List non-deleted renewals with optional policy and status filtering."""
        statement = RenewalService._renewals_query(policy_id, status, include_medical)
        statement = (
            statement.order_by(col(Renewal.renewal_period_start).desc())
            .offset(skip)
            .limit(limit)
        )
        return list(session.exec(statement).all())

    @staticmethod
    def count_renewals(
        *,
        session: Session,
        policy_id: uuid.UUID | None = None,
        status: RenewalStatus | None = None,
        include_medical: bool = True,
    ) -> int:
        """Count non-deleted renewals matching optional policy and status filters."""
        statement = RenewalService._renewals_query(policy_id, status, include_medical)
        count_statement = select(func.count()).select_from(statement.subquery())
        return session.exec(count_statement).one()

    @staticmethod
    def create_renewal(
        *,
        session: Session,
        renewal_in: RenewalCreate,
    ) -> Renewal:
        """Create a new renewal enforcing the single-active-renewal invariant."""
        if renewal_in.renewal_period_end < renewal_in.renewal_period_start:
            raise RenewalValidationError("Renewal end cannot precede its start.")
        policy = session.exec(
            select(Policy)
            .where(
                Policy.id == renewal_in.policy_id,
                col(Policy.deleted_at).is_(None),
            )
            .with_for_update()
        ).first()
        if not policy:
            raise RenewalNotFoundError("Policy not found")

        active_renewal = RenewalService.get_active_renewal_by_policy(
            session=session, policy_id=renewal_in.policy_id
        )
        if active_renewal:
            raise RenewalValidationError(
                f"Policy {policy.policy_number} already has an active renewal "
                f"({active_renewal.id}) in state '{active_renewal.status}'."
            )

        db_renewal = Renewal.model_validate(renewal_in)
        session.add(db_renewal)
        session.commit()
        session.refresh(db_renewal)
        return db_renewal

    @staticmethod
    def get_decisions(
        *, session: Session, renewal_id: uuid.UUID
    ) -> list[RenewalDecision]:
        return list(
            session.exec(
                select(RenewalDecision)
                .where(RenewalDecision.renewal_id == renewal_id)
                .order_by(col(RenewalDecision.version))
            ).all()
        )

    @staticmethod
    def _verified_payment(
        session: Session, renewal: Renewal, document_id: uuid.UUID | None
    ) -> DirectSettlementReceipt:
        policy = session.get(Policy, renewal.policy_id)
        product = (
            session.get(Product, policy.product_id)
            if policy and policy.product_id
            else None
        )
        if not policy or not product or not document_id:
            raise RenewalValidationError(
                "Renewal payment requires a policy, carrier and evidence."
            )
        receipts = session.exec(
            select(DirectSettlementReceipt)
            .where(
                DirectSettlementReceipt.evidence_document_id == document_id,
                DirectSettlementReceipt.client_id == policy.client_id,
                DirectSettlementReceipt.insurer_id == product.insurer_id,
                DirectSettlementReceipt.amount == renewal.agreed_premium,
                DirectSettlementReceipt.payment_date <= get_nairobi_today(),
                col(DirectSettlementReceipt.verified_at).is_not(None),
                col(DirectSettlementReceipt.verified_by_id).is_not(None),
                col(DirectSettlementReceipt.deleted_at).is_(None),
            )
            .with_for_update()
        ).all()
        if len(receipts) != 1:
            raise RenewalValidationError(
                "Finance must verify the insurer receipt for this renewal and agreed premium."
            )
        receipt = receipts[0]
        if (
            session.exec(
                select(DirectSettlementReversal).where(
                    DirectSettlementReversal.receipt_id == receipt.id
                )
            ).first()
            or session.exec(
                select(DirectSettlementAllocation).where(
                    DirectSettlementAllocation.receipt_id == receipt.id,
                    col(DirectSettlementAllocation.deleted_at).is_(None),
                )
            ).first()
        ):
            raise RenewalValidationError(
                "The renewal receipt has been reversed or already used."
            )
        return receipt

    @staticmethod
    def _record_decision(
        session: Session,
        renewal: Renewal,
        action: RenewalTransition,
        actor_id: uuid.UUID | None,
    ) -> None:
        target = action.target_status
        note = (action.decision_note or "").strip()
        required = {
            RenewalStatus.CLIENT_INVITED: {
                DocumentType.CARRIER_RENEWAL_NOTICE,
                DocumentType.OTHER,
            },
            RenewalStatus.PAID: {DocumentType.INSURER_RECEIPT},
            RenewalStatus.COMPLETED: {
                DocumentType.POLICY_SCHEDULE,
                DocumentType.COVER_NOTE,
            },
        }
        if target in required:
            if not action.confirmed or not action.document_id:
                raise RenewalValidationError(
                    "Select supporting evidence and confirm its review."
                )
            document = session.get(Document, action.document_id, with_for_update=True)
            if (
                not document
                or document.entity_type != DocumentEntityType.RENEWAL
                or document.entity_id != renewal.id
                or document.document_type not in required[target]
            ):
                raise RenewalValidationError(
                    "Evidence must match this renewal and the required document type."
                )
            if document.document_type == DocumentType.OTHER and not note:
                raise RenewalValidationError(
                    "Explain the alternative insurer evidence."
                )
        if target == RenewalStatus.PAID:
            RenewalService._verified_payment(session, renewal, action.document_id)
        if target == RenewalStatus.PAID and not note:
            raise RenewalValidationError(
                "Record client instructions and the verified payment reference."
            )
        if target == RenewalStatus.CLIENT_INVITED:
            proposed = (
                action.proposed_premium
                if action.proposed_premium is not None
                else renewal.proposed_premium
            )
            agreed = (
                action.agreed_premium
                if action.agreed_premium is not None
                else renewal.agreed_premium
            )
            if agreed is None:
                agreed = proposed
            if not proposed or proposed <= 0 or not agreed or agreed <= 0:
                raise RenewalValidationError(
                    "Record the proposed and reviewed premiums."
                )
            if (
                proposed != agreed or renewal.status == RenewalStatus.CHANGES_REQUESTED
            ) and not note:
                raise RenewalValidationError(
                    "Record the reason and insurer confirmation for revised terms."
                )
            if renewal.selected_calculation_id:
                calc = session.get(PremiumCalculation, renewal.selected_calculation_id)
                if (
                    not calc
                    or calc.policy_id != renewal.policy_id
                    or calc.renewal_id not in (None, renewal.id)
                    or calc.total_premium != agreed
                ):
                    raise RenewalValidationError(
                        "The selected calculation must match the reviewed terms."
                    )
            renewal.proposed_premium = proposed
            renewal.agreed_premium = agreed
        elif (
            action.agreed_premium is not None
            and action.agreed_premium != renewal.agreed_premium
        ):
            raise RenewalValidationError("Change terms through a reviewed invitation.")
        if target in {RenewalStatus.PAID, RenewalStatus.COMPLETED}:
            prior = RenewalService.get_decisions(session=session, renewal_id=renewal.id)
            if not any(
                event.stage == RenewalStatus.CLIENT_INVITED.value for event in prior
            ):
                raise RenewalValidationError(
                    "Reopen the terms for review before proceeding."
                )
            if target == RenewalStatus.COMPLETED and not any(
                event.stage == RenewalStatus.PAID.value for event in prior
            ):
                raise RenewalValidationError("Payment verification is missing.")
        session.add(
            RenewalDecision(
                renewal_id=renewal.id,
                version=renewal.version + 1,
                stage=target.value,
                actor_id=actor_id,
                document_id=action.document_id if target in required else None,
                details={
                    "note": note,
                    "confirmed": action.confirmed,
                    **renewal.model_dump(
                        mode="json",
                        include={
                            "renewal_period_start",
                            "renewal_period_end",
                            "previous_premium",
                            "proposed_premium",
                            "agreed_premium",
                            "selected_calculation_id",
                            "carrier_document_key",
                        },
                    ),
                },
            )
        )

    @staticmethod
    def transition_renewal(
        *,
        session: Session,
        renewal_id: uuid.UUID,
        transition_in: RenewalTransition,
        current_user_id: uuid.UUID | None = None,
    ) -> Renewal:
        """Transition a renewal to a new status under Optimistic Concurrency Control."""
        renewal = RenewalService._get_active_renewal_row(
            session=session, renewal_id=renewal_id, for_update=True
        )

        if renewal.status == transition_in.target_status == RenewalStatus.COMPLETED:
            decision = session.get(RenewalDecision, (renewal.id, renewal.version))
            if (
                decision
                and transition_in.confirmed
                and decision.document_id == transition_in.document_id
                and transition_in.expected_version == renewal.version - 1
            ):
                return renewal
        if renewal.version != transition_in.expected_version:
            raise RenewalConflictError(
                "Renewal was modified concurrently by another process. Please reload and try again.",
                current_version=renewal.version,
                provided_version=transition_in.expected_version,
            )

        target = transition_in.target_status
        allowed = ALLOWED_TRANSITIONS.get(renewal.status, set())
        if target not in allowed:
            raise RenewalValidationError(
                f"Invalid renewal transition from '{renewal.status}' to '{target}'. "
                f"Permitted: {[s.value for s in allowed]}"
            )

        RenewalService._record_decision(
            session, renewal, transition_in, current_user_id
        )
        now = get_datetime_utc()
        renewal.status = target
        renewal.version += 1

        if target == RenewalStatus.CHANGES_REQUESTED:
            renewal.invited_at = None
            renewal.paid_at = None
        elif target == RenewalStatus.CARRIER_RECEIVED:
            renewal.carrier_received_at = now
        elif target == RenewalStatus.CLIENT_INVITED:
            renewal.invited_at = now
        elif target == RenewalStatus.PAID:
            renewal.paid_at = now

        if target == RenewalStatus.COMPLETED:
            payment = session.get(RenewalDecision, (renewal.id, renewal.version - 1))
            if not payment or payment.stage != RenewalStatus.PAID.value:
                raise RenewalValidationError(
                    "Verify payment against the current reviewed terms."
                )
            receipt = RenewalService._verified_payment(
                session, renewal, payment.document_id
            )
            renewal.completed_at = now
            fallback_total = (
                renewal.agreed_premium
                if renewal.agreed_premium is not None
                else renewal.proposed_premium
            )
            issued_rn = PolicyService.issue_renewal_risk_note(
                session=session,
                policy_id=renewal.policy_id,
                calculation_id=renewal.selected_calculation_id,
                coverage_start=renewal.renewal_period_start,
                coverage_end=renewal.renewal_period_end,
                fallback_total=fallback_total,
                created_by_id=current_user_id,
                commit=False,
            )
            if (
                renewal.renewal_period_start is not None
                and renewal.renewal_period_end is not None
            ):
                from app.services.policy_term import PolicyTermService

                successor = PolicyTermService.register_term(
                    session=session,
                    policy_id=renewal.policy_id,
                    coverage_start=renewal.renewal_period_start,
                    coverage_end=renewal.renewal_period_end,
                    total_premium=fallback_total,
                    net_premium=issued_rn.net_premium if issued_rn else None,
                    agreed_cover=issued_rn.cover_snapshot if issued_rn else {},
                    source_type="renewal",
                    source_reference=f"ren:{renewal.id}",
                    risk_note_id=issued_rn.id if issued_rn else None,
                    evidence_document_id=transition_in.document_id,
                    commit=False,
                )

                # Post the debt and the previously unmatched receipt in the same transaction.
                today = get_nairobi_today()
                obligation = PremiumObligation(
                    policy_id=renewal.policy_id,
                    policy_term_id=successor.id,
                    client_id=receipt.client_id,
                    insurer_id=receipt.insurer_id,
                    payer_name=receipt.payer_name,
                    amount=receipt.amount,
                    transaction_type="renewal",
                    reference_number=f"REN-{renewal.id}",
                    issue_date=today,
                    due_date=renewal.renewal_period_start,
                )
                session.add(obligation)
                session.flush()
                session.add(
                    DirectSettlementAllocation(
                        receipt_id=receipt.id,
                        obligation_id=obligation.id,
                        amount=receipt.amount,
                        allocation_date=today,
                        recorded_by_id=current_user_id,
                    )
                )

        if transition_in.notes:
            renewal.notes = (
                f"{renewal.notes}\n[{now.isoformat()}] {transition_in.notes}"
                if renewal.notes
                else f"[{now.isoformat()}] {transition_in.notes}"
            )

        if target in TERMINAL_STATUSES:
            from app.models import (
                WorkQueueCategory,
                WorkQueueItem,
                WorkQueueStatus,
            )

            open_items = session.exec(
                select(WorkQueueItem).where(
                    WorkQueueItem.policy_id == renewal.policy_id,
                    col(WorkQueueItem.deleted_at).is_(None),
                    WorkQueueItem.category.in_(  # type: ignore[attr-defined]
                        [
                            WorkQueueCategory.EXPIRY,
                            WorkQueueCategory.OVERDUE_RENEWAL,
                        ]
                    ),
                    WorkQueueItem.status.in_(  # type: ignore[attr-defined]
                        [WorkQueueStatus.OPEN, WorkQueueStatus.IN_PROGRESS]
                    ),
                )
            ).all()
            for item in open_items:
                item.status = (
                    WorkQueueStatus.COMPLETED
                    if target == RenewalStatus.COMPLETED
                    else WorkQueueStatus.CANCELLED
                )
                item.completed_at = now
                item.completed_by_id = current_user_id
                item.updated_at = now
                session.add(item)

        session.add(renewal)
        session.commit()
        session.refresh(renewal)
        return renewal

    @staticmethod
    def update_renewal(
        *,
        session: Session,
        renewal_id: uuid.UUID,
        renewal_in: RenewalUpdate,
    ) -> Renewal:
        """Update renewal metadata with OCC verification."""
        renewal = RenewalService._get_active_renewal_row(
            session=session, renewal_id=renewal_id, for_update=True
        )

        if renewal.version != renewal_in.expected_version:
            raise RenewalConflictError(
                "Renewal was modified concurrently. Please reload.",
                current_version=renewal.version,
                provided_version=renewal_in.expected_version,
            )

        update_data = renewal_in.model_dump(
            exclude_unset=True, exclude={"expected_version"}
        )
        if renewal.status in TERMINAL_STATUSES or renewal.status in (
            RenewalStatus.PAID,
            RenewalStatus.CLIENT_INVITED,
        ):
            raise RenewalValidationError(
                "Reviewed terms are locked. Request changes before revising."
            )
        if update_data.get("selected_calculation_id") is not None:
            raise RenewalValidationError(
                "Use bind-calculation to select a calculation."
            )
        renewal.sqlmodel_update(update_data)
        renewal.version += 1
        session.add(renewal)
        session.commit()
        session.refresh(renewal)
        return renewal

    @staticmethod
    def bind_calculation(
        *,
        session: Session,
        renewal_id: uuid.UUID,
        bind_in: RenewalBindCalculation,
    ) -> Renewal:
        """Bind a PremiumCalculation to a Renewal under Optimistic Concurrency Control."""
        from app.services.premium_calculation import PremiumCalculationService

        renewal = RenewalService._get_active_renewal_row(
            session=session, renewal_id=renewal_id, for_update=True
        )

        if renewal.version != bind_in.expected_version:
            raise RenewalConflictError(
                "Renewal was modified concurrently. Please reload.",
                current_version=renewal.version,
                provided_version=bind_in.expected_version,
            )

        if renewal.status in TERMINAL_STATUSES or renewal.status in (
            RenewalStatus.PAID,
            RenewalStatus.CLIENT_INVITED,
        ):
            raise RenewalValidationError("Reviewed terms are locked.")
        calc = session.get(PremiumCalculation, bind_in.calculation_id)
        if not calc:
            raise RenewalNotFoundError("Premium calculation not found")

        if calc.renewal_id is not None and calc.renewal_id != renewal.id:
            raise RenewalValidationError(
                "Premium calculation belongs to a different renewal."
            )
        if calc.policy_id != renewal.policy_id:
            raise RenewalValidationError(
                "Premium calculation belongs to a different policy."
            )

        PremiumCalculationService.select_calculation(
            session, calc_id=calc.id, commit=False
        )
        renewal.selected_calculation_id = calc.id
        renewal.proposed_premium = calc.total_premium
        renewal.version += 1
        session.add(renewal)
        session.commit()
        session.refresh(renewal)
        return renewal

    @staticmethod
    def create_invitation(
        *,
        session: Session,
        invitation_in: InvitationCreate,
        user_id: uuid.UUID | None = None,
    ) -> Invitation:
        """Create a renewal invitation linked to an existing renewal and calculation."""
        renewal = RenewalService._get_active_renewal_row(
            session=session, renewal_id=invitation_in.renewal_id, for_update=True
        )
        calculation = session.get(PremiumCalculation, invitation_in.calculation_id)
        if not calculation:
            raise RenewalNotFoundError("Premium calculation not found")

        if (
            renewal.status != RenewalStatus.CLIENT_INVITED
            or renewal.selected_calculation_id != calculation.id
            or calculation.policy_id != renewal.policy_id
            or calculation.total_premium != renewal.agreed_premium
            or session.get(RenewalDecision, (renewal.id, renewal.version)) is None
        ):
            raise RenewalValidationError(
                "Invitation requires the reviewed calculation for this renewal."
            )
        invitation_data = invitation_in.model_dump()
        db_invitation = Invitation(**invitation_data, created_by_id=user_id)
        session.add(db_invitation)
        session.commit()
        session.refresh(db_invitation)
        return db_invitation

    @staticmethod
    def get_invitations_for_renewal(
        *,
        session: Session,
        renewal_id: uuid.UUID,
    ) -> list[Invitation]:
        """List invitations for a renewal ordered by most recently generated."""
        statement = (
            select(Invitation)
            .where(Invitation.renewal_id == renewal_id)
            .order_by(col(Invitation.generated_at).desc())
        )
        return list(session.exec(statement).all())
