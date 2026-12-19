import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast

from sqlalchemy import select as sa_select
from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, func, select

from app.models import (
    BusinessEvent,
    Client,
    Policy,
    PolicyCreate,
    PolicyPublic,
    PolicyStatus,
    PolicyUpdate,
    PremiumCalculationCreate,
    Product,
    RiskNote,
    RiskNoteCreate,
    RiskNoteRevisionCreate,
    RiskNoteStatus,
    TermEndorsement,
    TransactionType,
    get_datetime_utc,
    get_nairobi_today,
)
from app.services.premium_calculation import (
    PremiumCalculationResult,
    PremiumCalculationService,
    calculate_premium,
)

logger = logging.getLogger(__name__)


class PolicyError(Exception):
    """Base domain error for Policy and RiskNote operations."""


class PolicyNotFoundError(PolicyError):
    """Raised when a requested policy, product, or risk note does not exist."""


class PolicyConflictError(PolicyError):
    """Raised when a policy operation conflicts with existing state or uniqueness."""


class PolicyValidationError(PolicyError):
    """Raised when policy or risk note input or rating validation fails."""


def generate_risk_note_number(session: Session | None = None) -> str:
    prefix = "RN"
    if session is not None:
        from app.services.agency_profile import AgencyProfileService

        prefix = AgencyProfileService.get_prefix(session, "risk_note_prefix", "RN")
    return f"{prefix}-{uuid.uuid4().hex[:12].upper()}"


def calculate_annual_renewal_period(
    prior_coverage_end: date | None,
    *,
    fallback_start: date | None = None,
) -> tuple[date, date]:
    """Derive the next annual (coverage_start, coverage_end) pair with leap-year Feb 28 handling."""
    coverage_start = (
        prior_coverage_end + timedelta(days=1)
        if prior_coverage_end is not None
        else (fallback_start or date.today())
    )
    try:
        next_year_start = coverage_start.replace(year=coverage_start.year + 1)
    except ValueError:
        next_year_start = date(coverage_start.year + 1, 2, 28)
    coverage_end = next_year_start - timedelta(days=1)
    return coverage_start, coverage_end


def calculate_endorsement_prorata(
    *,
    old_result: PremiumCalculationResult,
    new_result: PremiumCalculationResult,
    coverage_start: date,
    coverage_end: date,
    effective_date: date,
) -> dict[str, Any]:
    """Compute pro-rata endorsement deltas and financial breakdown without DB access."""
    total_days = max(1, (coverage_end - coverage_start).days)
    remaining_days = max(0, (coverage_end - effective_date).days)
    prorata_factor = Decimal(str(remaining_days)) / Decimal(str(total_days))

    new_comm = new_result.commission_amount or Decimal("0.00")
    old_comm = old_result.commission_amount or Decimal("0.00")

    delta_net = (
        (new_result.net_premium - old_result.net_premium) * prorata_factor
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    delta_comm = ((new_comm - old_comm) * prorata_factor).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    new_levies = {
        "training_levy": new_result.training_levy,
        "phcf": new_result.phcf,
        "stamp_duty": new_result.stamp_duty,
    }
    old_levies = {
        "training_levy": old_result.training_levy,
        "phcf": old_result.phcf,
        "stamp_duty": old_result.stamp_duty,
    }
    all_levy_keys = ("training_levy", "phcf", "stamp_duty")
    delta_levies = {
        k: (
            (new_levies.get(k, Decimal("0")) - old_levies.get(k, Decimal("0")))
            if k == "stamp_duty"
            else (new_levies.get(k, Decimal("0")) - old_levies.get(k, Decimal("0")))
            * prorata_factor
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        for k in all_levy_keys
    }

    delta_taxes_total = sum(delta_levies.values(), Decimal("0.00"))
    delta_total = delta_net + delta_taxes_total

    from app.schemas import FinancialBreakdown, StatutoryTaxes

    financial_breakdown = FinancialBreakdown(
        basic_premium=delta_net,
        net_premium=delta_net,
        taxes=StatutoryTaxes(
            training_levy=delta_levies["training_levy"],
            phcf=delta_levies["phcf"],
            stamp_duty=delta_levies["stamp_duty"],
        ),
        total_taxes=delta_taxes_total,
        stamp_duty_exempt=new_result.exempt_stamp_duty,
        commission_amount=delta_comm,
        total_premium=delta_total,
        components=new_result.calculation_detail.get("components", []),
        benefits=new_result.calculation_detail.get("benefits", []),
        prorata_info={
            "remaining_days": remaining_days,
            "total_days": total_days,
            "factor": str(prorata_factor),
        },
    ).model_dump(mode="json")

    return {
        "delta_net": delta_net,
        "delta_comm": delta_comm,
        "delta_levies": delta_levies,
        "delta_total": delta_total,
        "financial_breakdown": financial_breakdown,
    }


class PolicyService:
    @staticmethod
    def to_numeric_dict(data: Any) -> Any:
        """Recursively convert Decimals to strings for JSON serialization."""
        if isinstance(data, dict):
            return {k: PolicyService.to_numeric_dict(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [PolicyService.to_numeric_dict(v) for v in data]
        elif isinstance(data, Decimal):
            return str(data)
        return data

    @staticmethod
    def create_policy(
        *,
        session: Session,
        policy_in: PolicyCreate,
        cover_snapshot: dict[str, Any] | None = None,
        risk_details: dict[str, Any] | None = None,
        coverage_start: date,
        coverage_end: date,
        current_user_id: uuid.UUID | None = None,
    ) -> Policy:
        """
        Create a Policy with an initial Risk Note (New Business) in a single atomic transaction.
        """
        existing = PolicyService.get_policy_by_policy_number(
            session=session, policy_number=policy_in.policy_number
        )
        if existing:
            raise PolicyConflictError(
                "The policy with this number already exists in the system."
            )

        from app.services.client_intake import (
            ClientIntakeService,
            ClientIntakeValidationError,
        )

        try:
            ClientIntakeService.assert_action_allowed(
                session=session,
                client_id=policy_in.client_id,
                action="placement",
            )
        except ClientIntakeValidationError as exc:
            raise PolicyValidationError(str(exc)) from exc

        effective_snapshot = (
            cover_snapshot if cover_snapshot is not None else (risk_details or {})
        )
        product = session.get(Product, policy_in.product_id)
        if not product or product.deleted_at is not None:
            raise PolicyNotFoundError("Product not found")

        try:
            result = calculate_premium(
                inputs=effective_snapshot,
                product=product,
                session=session,
                as_of_date=coverage_start,
            )
        except Exception as e:
            logger.exception("Validation or Rating failure")
            raise PolicyValidationError(
                f"Invalid risk details for {product.class_of_insurance}: {str(e)}"
            ) from e

        policy = Policy.model_validate(policy_in)
        session.add(policy)
        session.flush()

        from app.schemas import FinancialBreakdown, StatutoryTaxes

        financial_breakdown = FinancialBreakdown(
            basic_premium=result.basic_premium,
            net_premium=result.net_premium,
            taxes=StatutoryTaxes(
                training_levy=result.training_levy,
                phcf=result.phcf,
                stamp_duty=result.stamp_duty,
            ),
            total_taxes=result.total_taxes,
            stamp_duty_exempt=result.exempt_stamp_duty,
            commission_amount=result.commission_amount or Decimal("0.00"),
            total_premium=result.total_premium,
            components=result.calculation_detail.get("components", []),
            benefits=result.calculation_detail.get("benefits", []),
        ).model_dump(mode="json")

        risk_note_in = RiskNoteCreate(
            policy_id=policy.id,
            transaction_type=TransactionType.NEW_BUSINESS,
            status=RiskNoteStatus.ISSUED,
            effective_date=coverage_start,
            coverage_start=coverage_start,
            coverage_end=coverage_end,
            net_premium=result.net_premium,
            financial_breakdown=financial_breakdown,
            commission_amount=result.commission_amount or Decimal("0.00"),
            total_amount=result.total_premium,
            cover_snapshot=PolicyService.to_numeric_dict(result.input_snapshot),
            created_by_id=current_user_id,
        )

        issued_rn = PolicyService.issue_risk_note(
            session=session,
            policy=policy,
            product=product,
            risk_note_in=risk_note_in,
            supersede=False,
            created_by_id=current_user_id,
            commit=False,
        )

        from app.services.policy_term import PolicyTermService

        PolicyTermService.register_term(
            session=session,
            policy_id=policy.id,
            coverage_start=coverage_start,
            coverage_end=coverage_end,
            sum_insured=(
                Decimal(str(effective_snapshot["sum_insured"]))
                if effective_snapshot.get("sum_insured") is not None
                else None
            ),
            net_premium=result.net_premium,
            total_premium=result.total_premium,
            agreed_cover=PolicyService.to_numeric_dict(result.input_snapshot),
            source_type="placement",
            risk_note_id=issued_rn.id if issued_rn else None,
            commit=False,
        )

        PolicyService._record_selected_calculation(
            session=session,
            policy_id=policy.id,
            business_event=BusinessEvent.NEW_BUSINESS,
            rating_date=coverage_start,
            result=result,
            user_id=current_user_id,
        )
        if PolicyService.is_motor_product(product):
            PolicyService._sync_motor_vehicle(
                session=session,
                policy_id=policy.id,
                risk_details=effective_snapshot,
            )
        session.commit()
        session.refresh(policy)

        return policy

    @staticmethod
    def create_policy_container(*, session: Session, policy_in: PolicyCreate) -> Policy:
        """Persist a Policy container without rating or RiskNote generation (e.g., Medical or seeded policies)."""
        existing = PolicyService.get_policy_by_policy_number(
            session=session, policy_number=policy_in.policy_number
        )
        if existing:
            raise PolicyConflictError(
                "The policy with this number already exists in the system."
            )

        from app.services.client_intake import (
            ClientIntakeService,
            ClientIntakeValidationError,
        )

        try:
            ClientIntakeService.assert_action_allowed(
                session=session,
                client_id=policy_in.client_id,
                action="placement",
            )
        except ClientIntakeValidationError as exc:
            raise PolicyValidationError(str(exc)) from exc
        policy = Policy.model_validate(policy_in)
        session.add(policy)
        session.commit()
        session.refresh(policy)
        return policy

    @staticmethod
    def get_policy(*, session: Session, policy_id: uuid.UUID) -> Policy:
        statement = (
            select(Policy)
            .where(Policy.id == policy_id)
            .where(Policy.deleted_at == None)
            .options(selectinload(cast(Any, Policy.product)))
        )
        policy = session.exec(statement).first()
        if not policy:
            raise PolicyNotFoundError("Policy not found")
        return policy

    @staticmethod
    def get_policies_by_client_id(
        *, session: Session, client_id: uuid.UUID
    ) -> Sequence[Policy]:
        statement = (
            select(Policy)
            .where(Policy.client_id == client_id)
            .where(Policy.deleted_at == None)
            .options(selectinload(cast(Any, Policy.product)))
        )
        return session.exec(statement).all()

    @staticmethod
    def list_policies(
        *,
        session: Session,
        skip: int = 0,
        limit: int = 100,
        client_id: uuid.UUID | None = None,
        include_medical: bool = True,
    ) -> tuple[list[Policy], int]:
        base = select(Policy).where(Policy.deleted_at == None)
        if not include_medical:
            from sqlmodel import col

            medical_products = select(Product.id).where(
                col(Product.class_of_insurance).ilike("%medical%")
            )
            base = base.where(
                col(Policy.product_id).is_(None)
                | col(Policy.product_id).not_in(medical_products)
            )
        if client_id:
            base = base.where(Policy.client_id == client_id)
        count_stmt = select(func.count()).select_from(base.subquery())
        count = session.exec(count_stmt).one()
        items_stmt = (
            base.options(selectinload(cast(Any, Policy.product)))
            .offset(skip)
            .limit(limit)
        )
        items = list(session.exec(items_stmt).all())
        return items, count

    @staticmethod
    def update_policy(
        *, session: Session, policy_id: uuid.UUID, policy_in: PolicyUpdate
    ) -> Policy:
        db_policy = PolicyService.get_policy(session=session, policy_id=policy_id)
        policy_data = policy_in.model_dump(exclude_unset=True)
        new_number = policy_data.get("policy_number")
        if new_number and new_number != db_policy.policy_number:
            existing = PolicyService.get_policy_by_policy_number(
                session=session, policy_number=new_number
            )
            if existing and existing.id != db_policy.id:
                raise PolicyConflictError(
                    "The policy with this number already exists in the system."
                )
        db_policy.sqlmodel_update(policy_data)
        session.add(db_policy)
        session.commit()
        session.refresh(db_policy)
        return db_policy

    @staticmethod
    def delete_policy(*, session: Session, policy_id: uuid.UUID) -> None:
        db_policy = PolicyService.get_policy(session=session, policy_id=policy_id)
        db_policy.deleted_at = get_datetime_utc()
        session.add(db_policy)
        session.commit()

    @staticmethod
    def create_endorsement(
        *,
        session: Session,
        policy_id: uuid.UUID,
        updated_cover_snapshot: dict[str, Any] | None = None,
        updated_risk_details: dict[str, Any] | None = None,
        change_description: str,
        effective_date: date | None = None,
        current_user_id: uuid.UUID | None = None,
    ) -> RiskNote:
        """
        Create a mid-term modification (Endorsement) using a full updated snapshot in a single atomic transaction.
        """
        policy = session.exec(
            select(Policy)
            .where(Policy.id == policy_id)
            .where(Policy.deleted_at == None)
            .options(selectinload(cast(Any, Policy.product)))
        ).first()
        if not policy or not policy.product:
            raise PolicyNotFoundError("Policy or Product not found")
        if PolicyService.is_medical_product(policy.product):
            raise PolicyValidationError(
                "Medical policies do not support Risk Note endorsements"
            )

        effective_snapshot = (
            updated_cover_snapshot
            if updated_cover_snapshot is not None
            else (updated_risk_details or {})
        )

        from app.services.policy_term import PolicyTermService

        effective_date = effective_date or get_nairobi_today()
        term = PolicyTermService.endorsement_target(session, policy.id, effective_date)
        active_notes = PolicyService._get_active_risk_notes(
            session=session, policy_id=policy.id
        )
        current_rn = active_notes[0] if active_notes else None
        if not current_rn:
            raise PolicyValidationError("No active risk note found")
        if (current_rn.coverage_start, current_rn.coverage_end) != (
            term.coverage_start,
            term.coverage_end,
        ):
            raise PolicyValidationError(
                "The active slip must match the term being endorsed."
            )

        try:
            new_result = calculate_premium(
                inputs=effective_snapshot,
                product=policy.product,
                session=session,
                as_of_date=effective_date,
            )
            old_result = calculate_premium(
                inputs=current_rn.cover_snapshot,
                product=policy.product,
                session=session,
                as_of_date=effective_date,
                validate_inputs=False,
            )
        except Exception as e:
            raise PolicyValidationError(str(e)) from e

        prorata = calculate_endorsement_prorata(
            old_result=old_result,
            new_result=new_result,
            coverage_start=current_rn.coverage_start,
            coverage_end=current_rn.coverage_end,
            effective_date=effective_date,
        )

        risk_note_in = RiskNoteCreate(
            policy_id=policy.id,
            transaction_type=TransactionType.ENDORSEMENT,
            previous_risk_note_id=current_rn.id,
            status=RiskNoteStatus.ISSUED,
            effective_date=effective_date,
            coverage_start=current_rn.coverage_start,
            coverage_end=current_rn.coverage_end,
            net_premium=prorata["delta_net"],
            financial_breakdown=prorata["financial_breakdown"],
            commission_amount=prorata["delta_comm"],
            total_amount=prorata["delta_total"],
            cover_snapshot=PolicyService.to_numeric_dict(new_result.input_snapshot),
            special_clauses=[change_description],
            created_by_id=current_user_id,
        )

        endorsement_rn = PolicyService.issue_risk_note(
            session=session,
            policy=policy,
            risk_note_in=risk_note_in,
            product=policy.product,
            supersede=True,
            target_risk_note=current_rn,
            created_by_id=current_user_id,
            commit=False,
        )
        assert endorsement_rn is not None
        session.flush()
        session.add(
            TermEndorsement(
                risk_note_id=endorsement_rn.id,
                term_id=term.id,
                effective_date=effective_date,
                cover=endorsement_rn.cover_snapshot,
                net_delta=endorsement_rn.net_premium,
                total_delta=endorsement_rn.total_amount,
            )
        )

        PolicyService._record_selected_calculation(
            session=session,
            policy_id=policy.id,
            business_event=BusinessEvent.COVER_CHANGE,
            rating_date=effective_date,
            result=new_result,
            user_id=current_user_id,
        )
        session.commit()
        session.refresh(endorsement_rn)

        return endorsement_rn

    @staticmethod
    def get_policy_by_policy_number(
        *, session: Session, policy_number: str
    ) -> Policy | None:
        statement = (
            select(Policy)
            .where(Policy.policy_number == policy_number)
            .where(Policy.deleted_at == None)
        )
        return session.exec(statement).first()

    @staticmethod
    def _add_risk_note(
        *,
        session: Session,
        risk_note_in: RiskNoteCreate,
        created_by_id: uuid.UUID | None = None,
    ) -> RiskNote:
        if created_by_id:
            risk_note_in.created_by_id = created_by_id
        if not risk_note_in.risk_note_number:
            risk_note_in.risk_note_number = generate_risk_note_number(session)

        risk_note = RiskNote.model_validate(risk_note_in)
        session.add(risk_note)
        return risk_note

    @staticmethod
    def _get_active_risk_notes(
        *, session: Session, policy_id: uuid.UUID
    ) -> list[RiskNote]:
        """Return non-deleted ISSUED RiskNotes for a policy, newest first."""
        return list(
            session.exec(
                select(RiskNote)
                .where(
                    RiskNote.policy_id == policy_id,
                    RiskNote.status == RiskNoteStatus.ISSUED,
                    RiskNote.deleted_at == None,
                )
                .order_by(RiskNote.created_at.desc())  # type: ignore[attr-defined]
            ).all()
        )

    @staticmethod
    def _record_selected_calculation(
        *,
        session: Session,
        policy_id: uuid.UUID,
        business_event: BusinessEvent,
        rating_date: date,
        result: PremiumCalculationResult,
        user_id: uuid.UUID | None,
    ) -> None:
        """Persist a selected PremiumCalculation from a RatingResult without committing."""
        PremiumCalculationService.record_calculation(
            session,
            calc_in=PremiumCalculationCreate(
                policy_id=policy_id,
                business_event=business_event,
                rating_date=rating_date,
                rate_table_version_id=result.rate_table_version_id,
                input_snapshot=PolicyService.to_numeric_dict(result.input_snapshot),
                rule_provenance=PolicyService.to_numeric_dict(result.rule_provenance),
                calculation_detail=PolicyService.to_numeric_dict(
                    result.calculation_detail
                ),
                total_premium=result.total_premium,
                is_selected=True,
            ),
            user_id=user_id,
            commit=False,
        )

    @staticmethod
    def is_medical_product(product: Product | None) -> bool:
        """Return True if the product belongs to the Medical class (ADR-0001)."""
        return bool(product and product.is_medical)

    @staticmethod
    def is_motor_product(product: Product | None) -> bool:
        """Return True if the product belongs to a Motor insurance class."""
        return bool(product and "motor" in product.class_of_insurance.strip().lower())

    @staticmethod
    def issue_risk_note(
        *,
        session: Session,
        policy: Policy,
        risk_note_in: RiskNoteCreate,
        product: Product | None = None,
        supersede: bool = False,
        target_risk_note: RiskNote | None = None,
        created_by_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> RiskNote | None:
        """
        Consolidated RiskNote issuance and superseding seam on Policy.

        Enforces ADR-0001 Medical exemption (returns None without persisting a RiskNote)
        and, when supersede=True, marks all non-deleted ISSUED RiskNotes on the Policy
        as REPLACED while linking previous_risk_note_id to the targeted or latest prior
        ISSUED RiskNote.
        """
        resolved_product = product or session.get(Product, policy.product_id)
        if PolicyService.is_medical_product(resolved_product):
            return None

        if supersede:
            prior_issued = PolicyService._get_active_risk_notes(
                session=session, policy_id=policy.id
            )
            previous_id = (
                target_risk_note.id
                if target_risk_note is not None
                else (prior_issued[0].id if prior_issued else None)
            )
            if risk_note_in.previous_risk_note_id is None and previous_id is not None:
                risk_note_in.previous_risk_note_id = previous_id

            for prior_rn in prior_issued:
                prior_rn.status = RiskNoteStatus.REPLACED
                session.add(prior_rn)

        risk_note = PolicyService._add_risk_note(
            session=session, risk_note_in=risk_note_in, created_by_id=created_by_id
        )
        if commit:
            session.commit()
            session.refresh(risk_note)
        return risk_note

    @staticmethod
    def issue_renewal_risk_note(
        *,
        session: Session,
        policy_id: uuid.UUID,
        calculation_id: uuid.UUID | None = None,
        coverage_start: date,
        coverage_end: date,
        fallback_total: Decimal | None = None,
        created_by_id: uuid.UUID | None = None,
        commit: bool = False,
    ) -> RiskNote | None:
        """
        Bind a successor RiskNote on Renewal completion for non-Medical policies.

        Resolves the prior ISSUED RiskNote, uses the reviewed renewal period, loads PremiumCalculation when present,
        skips Medical policies (ADR-0001), and serializes fallback financial_breakdown
        as Decimal strings via to_numeric_dict.
        """
        policy = PolicyService.get_policy(session=session, policy_id=policy_id)
        product = session.get(Product, policy.product_id)
        if PolicyService.is_medical_product(product):
            return None

        active_notes = PolicyService._get_active_risk_notes(
            session=session, policy_id=policy.id
        )
        prior_note = active_notes[0] if active_notes else None

        from app.models import PremiumCalculation

        calc = (
            session.get(PremiumCalculation, calculation_id)
            if calculation_id is not None
            else None
        )
        from app.schemas import FinancialBreakdown, StatutoryTaxes

        if calc is not None:
            detail = calc.calculation_detail or {}
            total_amount = calc.total_premium
            net_premium = Decimal(str(detail.get("net_premium", total_amount)))
            commission_amount = Decimal(str(detail.get("commission_amount", "0.00")))
            raw_taxes = detail.get("taxes") or {}
            financial_breakdown = FinancialBreakdown(
                basic_premium=Decimal(str(detail.get("basic_premium", net_premium))),
                net_premium=net_premium,
                taxes=StatutoryTaxes(
                    training_levy=Decimal(str(raw_taxes.get("training_levy", "0.00"))),
                    phcf=Decimal(str(raw_taxes.get("phcf", "0.00"))),
                    stamp_duty=Decimal(str(raw_taxes.get("stamp_duty", "0.00"))),
                ),
                total_taxes=Decimal(str(detail.get("total_taxes", "0.00"))),
                stamp_duty_exempt=bool(detail.get("stamp_duty_exempt", False)),
                commission_amount=commission_amount,
                total_premium=total_amount,
                components=detail.get("components", []),
                benefits=detail.get("benefits", []),
            ).model_dump(mode="json")
            cover_snapshot = PolicyService.to_numeric_dict(
                dict(calc.input_snapshot or {})
            )
        else:
            resolved_total = (
                fallback_total if fallback_total is not None else Decimal("0.00")
            )
            total_amount = resolved_total
            net_premium = resolved_total
            commission_amount = Decimal("0.00")
            financial_breakdown = FinancialBreakdown(
                basic_premium=resolved_total,
                net_premium=resolved_total,
                total_premium=resolved_total,
            ).model_dump(mode="json")
            cover_snapshot = dict(prior_note.cover_snapshot) if prior_note else {}

        risk_note_in = RiskNoteCreate(
            policy_id=policy.id,
            transaction_type=TransactionType.RENEWAL,
            previous_risk_note_id=prior_note.id if prior_note else None,
            status=RiskNoteStatus.ISSUED,
            effective_date=coverage_start,
            coverage_start=coverage_start,
            coverage_end=coverage_end,
            net_premium=net_premium,
            financial_breakdown=financial_breakdown,
            commission_amount=commission_amount,
            total_amount=total_amount,
            cover_snapshot=cover_snapshot,
            created_by_id=created_by_id,
        )
        return PolicyService.issue_risk_note(
            session=session,
            policy=policy,
            risk_note_in=risk_note_in,
            product=product,
            supersede=True,
            target_risk_note=prior_note,
            created_by_id=created_by_id,
            commit=commit,
        )

    @staticmethod
    def create_risk_note(
        *,
        session: Session,
        risk_note_in: RiskNoteCreate,
        created_by_id: uuid.UUID | None = None,
    ) -> RiskNote:
        """Persist a standalone RiskNote and commit atomically."""
        risk_note = PolicyService._add_risk_note(
            session=session, risk_note_in=risk_note_in, created_by_id=created_by_id
        )
        session.commit()
        session.refresh(risk_note)
        return risk_note

    @staticmethod
    def get_risk_note(*, session: Session, risk_note_id: uuid.UUID) -> RiskNote:
        risk_note = session.exec(
            select(RiskNote)
            .where(RiskNote.id == risk_note_id)
            .where(RiskNote.deleted_at == None)
        ).first()
        if not risk_note:
            raise PolicyNotFoundError("Risk note not found")
        return risk_note

    @staticmethod
    def list_risk_notes(
        *,
        session: Session,
        skip: int = 0,
        limit: int = 100,
        policy_id: uuid.UUID | None = None,
        client_id: uuid.UUID | None = None,
        uninvoiced_only: bool = False,
    ) -> tuple[list[RiskNote], int]:
        statement = select(RiskNote).where(RiskNote.deleted_at == None)
        if policy_id:
            statement = statement.where(RiskNote.policy_id == policy_id)
        if client_id:
            statement = statement.join(Policy).where(
                Policy.client_id == client_id, Policy.deleted_at == None
            )
        if uninvoiced_only:
            statement = statement.where(~RiskNote.invoice_line_items.any())  # type: ignore[attr-defined]
            statement = statement.where(RiskNote.status != RiskNoteStatus.DRAFT)
        count_stmt = select(func.count()).select_from(statement.subquery())
        count = session.exec(count_stmt).one()
        items = list(session.exec(statement.offset(skip).limit(limit)).all())
        return items, count

    @staticmethod
    def create_risk_note_revision(
        *,
        session: Session,
        risk_note_id: uuid.UUID,
        revision_in: RiskNoteRevisionCreate,
        created_by_id: uuid.UUID,
    ) -> RiskNote:
        """Append a non-financial clause revision and mark the prior risk note as REPLACED atomically."""
        current_rn = PolicyService.get_risk_note(
            session=session, risk_note_id=risk_note_id
        )
        if current_rn.status == RiskNoteStatus.REPLACED:
            raise PolicyValidationError("Risk note has already been replaced")

        policy = session.get(Policy, current_rn.policy_id)
        if not policy or policy.deleted_at is not None:
            raise PolicyNotFoundError("Policy not found")
        product = session.get(Product, policy.product_id)
        if PolicyService.is_medical_product(product):
            raise PolicyValidationError(
                "Medical policies do not support Risk Note revisions"
            )

        risk_note_in = RiskNoteCreate(
            policy_id=current_rn.policy_id,
            transaction_type=current_rn.transaction_type,
            status=RiskNoteStatus.ISSUED,
            previous_risk_note_id=current_rn.id,
            effective_date=current_rn.effective_date,
            coverage_start=current_rn.coverage_start,
            coverage_end=current_rn.coverage_end,
            net_premium=current_rn.net_premium,
            financial_breakdown=current_rn.financial_breakdown,
            commission_amount=current_rn.commission_amount,
            total_amount=current_rn.total_amount,
            cover_snapshot=(
                revision_in.cover_snapshot
                if revision_in.cover_snapshot is not None
                else current_rn.cover_snapshot
            ),
            special_clauses=revision_in.special_clauses,
            created_by_id=created_by_id,
        )

        revised_rn = PolicyService.issue_risk_note(
            session=session,
            policy=policy,
            risk_note_in=risk_note_in,
            product=product,
            supersede=True,
            target_risk_note=current_rn,
            created_by_id=created_by_id,
            commit=True,
        )
        assert revised_rn is not None
        return revised_rn

    @staticmethod
    def get_active_policy_expirations(
        *, session: Session, as_of: date | None = None
    ) -> list["ActivePolicyExpiration"]:  # noqa: UP037
        """Project active policies using confirmed PolicyTerm authority (with legacy RiskNote/Renewal fallback, never an invented annual default)."""
        from app.models import PolicyTerm, PolicyTermStatus, Renewal, RenewalStatus

        effective_as_of = as_of or get_datetime_utc().date()
        latest_term = (
            select(
                col(PolicyTerm.policy_id).label("policy_id"),
                col(PolicyTerm.coverage_end).label("coverage_end"),
            )
            .where(PolicyTerm.deleted_at.is_(None))  # type: ignore[union-attr]
            .where(PolicyTerm.status == PolicyTermStatus.CONFIRMED)
            .distinct(col(PolicyTerm.policy_id))
            .order_by(col(PolicyTerm.policy_id), col(PolicyTerm.coverage_end).desc())
            .subquery()
        )
        latest_rn = (
            select(
                col(RiskNote.policy_id).label("policy_id"),
                col(RiskNote.coverage_end).label("coverage_end"),
            )
            .where(RiskNote.deleted_at.is_(None))  # type: ignore[union-attr]
            .where(RiskNote.status == RiskNoteStatus.ISSUED)
            .where(col(RiskNote.coverage_end).is_not(None))
            .distinct(col(RiskNote.policy_id))
            .order_by(col(RiskNote.policy_id), col(RiskNote.created_at).desc())
            .subquery()
        )
        latest_completed_renewal = (
            select(
                col(Renewal.policy_id).label("policy_id"),
                col(Renewal.renewal_period_end).label("renewal_period_end"),
            )
            .where(Renewal.deleted_at.is_(None))  # type: ignore[union-attr]
            .where(Renewal.status == RenewalStatus.COMPLETED)
            .where(col(Renewal.renewal_period_end).is_not(None))
            .distinct(col(Renewal.policy_id))
            .order_by(col(Renewal.policy_id), col(Renewal.renewal_period_end).desc())
            .subquery()
        )
        rows = session.execute(
            sa_select(
                Policy,
                col(Client.name),
                latest_term.c.coverage_end,
                latest_rn.c.coverage_end,
                latest_completed_renewal.c.renewal_period_end,
            )
            .join(Client, col(Policy.client_id) == col(Client.id))
            .outerjoin(latest_term, latest_term.c.policy_id == col(Policy.id))
            .outerjoin(latest_rn, latest_rn.c.policy_id == col(Policy.id))
            .outerjoin(
                latest_completed_renewal,
                latest_completed_renewal.c.policy_id == Policy.id,
            )
            .where(Policy.deleted_at.is_(None))  # type: ignore[union-attr]
            .where(col(Policy.status) == PolicyStatus.ACTIVE)
        ).all()

        results: list[ActivePolicyExpiration] = []
        for (
            policy,
            client_name,
            term_coverage_end,
            rn_coverage_end,
            renewal_period_end,
        ) in rows:
            if term_coverage_end is not None:
                coverage_end = term_coverage_end
            elif rn_coverage_end is not None:
                coverage_end = rn_coverage_end
            elif renewal_period_end is not None:
                coverage_end = renewal_period_end
            else:
                continue
            results.append(
                ActivePolicyExpiration(
                    policy=policy,
                    client_name=client_name,
                    coverage_end=coverage_end,
                    days_left=(coverage_end - effective_as_of).days,
                )
            )
        return results

    @staticmethod
    def to_public(policy: Policy, *, session: Session | None = None) -> PolicyPublic:
        """Hydrate PolicyPublic with active term dates, active_note, active_calculation, and vehicles."""
        from app.models import (
            PremiumCalculation,
            PremiumCalculationPublic,
            Renewal,
            RenewalStatus,
            RiskNotePublic,
            VehiclePublic,
        )

        res = PolicyPublic.model_validate(policy)

        # Filter soft-deleted vehicles
        active_vehicles = [
            VehiclePublic.model_validate(v)
            for v in (policy.vehicles or [])
            if v.deleted_at is None
        ]
        res.vehicles = active_vehicles

        # Active RiskNote: latest ISSUED, else most recent
        active_rn = next(
            (
                rn
                for rn in (policy.risk_notes or [])
                if rn.status == RiskNoteStatus.ISSUED
            ),
            None,
        )
        if not active_rn and policy.risk_notes:
            active_rn = policy.risk_notes[0]

        if active_rn is not None:
            res.active_note = RiskNotePublic.model_validate(active_rn)

        # Active PremiumCalculation
        active_calc: PremiumCalculation | None = None
        if session is not None:
            active_calc = session.exec(
                select(PremiumCalculation)
                .where(
                    PremiumCalculation.policy_id == policy.id,
                    PremiumCalculation.is_selected.is_(True),  # type: ignore[attr-defined]
                )
                .order_by(PremiumCalculation.created_at.desc())  # type: ignore[attr-defined]
            ).first()
            if active_calc is None:
                active_calc = session.exec(
                    select(PremiumCalculation)
                    .where(PremiumCalculation.policy_id == policy.id)
                    .order_by(PremiumCalculation.created_at.desc())  # type: ignore[attr-defined]
                ).first()

        if active_calc is not None:
            res.active_calculation = PremiumCalculationPublic.model_validate(
                active_calc
            )

        # Active term dates (coverage_start, coverage_end): confirmed PolicyTerm first, else evidenced RiskNote / Renewal
        active_term = None
        if session is not None:
            from app.models import PolicyTerm, PolicyTermStatus

            active_term = session.exec(
                select(PolicyTerm)
                .where(
                    PolicyTerm.policy_id == policy.id,
                    PolicyTerm.deleted_at.is_(None),  # type: ignore[union-attr]
                    PolicyTerm.status == PolicyTermStatus.CONFIRMED,
                )
                .order_by(PolicyTerm.coverage_end.desc())  # type: ignore[attr-defined]
            ).first()

        if active_term is not None:
            res.coverage_start = active_term.coverage_start
            res.coverage_end = active_term.coverage_end
        elif (
            active_rn is not None
            and active_rn.coverage_start is not None
            and active_rn.coverage_end is not None
        ):
            res.coverage_start = active_rn.coverage_start
            res.coverage_end = active_rn.coverage_end
        else:
            latest_renewal = next(
                (
                    r
                    for r in (policy.renewals or [])
                    if r.deleted_at is None
                    and r.status == RenewalStatus.COMPLETED
                    and r.renewal_period_start is not None
                    and r.renewal_period_end is not None
                ),
                None,
            )
            if latest_renewal is None and session is not None:
                latest_renewal = session.exec(
                    select(Renewal)
                    .where(Renewal.policy_id == policy.id)
                    .where(Renewal.deleted_at.is_(None))  # type: ignore[union-attr]
                    .where(Renewal.status == RenewalStatus.COMPLETED)
                    .where(col(Renewal.renewal_period_end).is_not(None))
                    .order_by(Renewal.renewal_period_end.desc())  # type: ignore[attr-defined]
                ).first()

            if latest_renewal is not None:
                res.coverage_start = latest_renewal.renewal_period_start
                res.coverage_end = latest_renewal.renewal_period_end

        return res

    @staticmethod
    def _sync_motor_vehicle(
        *,
        session: Session,
        policy_id: uuid.UUID,
        risk_details: dict[str, Any],
    ) -> Any:
        """Create or update the primary Vehicle record for a Motor Policy from risk_details."""
        from app.models import Vehicle

        vehicle_data = (
            risk_details["vehicle"]
            if isinstance(risk_details.get("vehicle"), dict)
            else risk_details
        )
        reg = vehicle_data.get("registration_number")
        if not reg or not str(reg).strip():
            return None

        reg_str = str(reg).strip().upper()
        make = str(vehicle_data.get("make") or "Unknown").strip()
        model = str(vehicle_data.get("model") or "Unknown").strip()
        raw_year = vehicle_data.get("year_of_manufacture") or vehicle_data.get("year")
        year = int(raw_year) if raw_year is not None else date.today().year
        raw_sum = (
            vehicle_data.get("sum_insured") or vehicle_data.get("insured_value") or 0
        )
        insured_value = Decimal(str(raw_sum)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

        existing = session.exec(
            select(Vehicle).where(
                Vehicle.policy_id == policy_id,
                Vehicle.registration_number == reg_str,
                Vehicle.deleted_at.is_(None),  # type: ignore[union-attr]
            )
        ).first()
        if existing is not None:
            existing.make = make
            existing.model = model
            existing.year_of_manufacture = year
            existing.insured_value = insured_value
            session.add(existing)
            return existing

        vehicle = Vehicle(
            policy_id=policy_id,
            registration_number=reg_str,
            make=make,
            model=model,
            year_of_manufacture=year,
            insured_value=insured_value,
        )
        session.add(vehicle)
        return vehicle

    @staticmethod
    def create_vehicle(*, session: Session, vehicle_in: Any) -> Any:
        """Register a Vehicle asset, validating Policy existence and Motor class."""
        from app.models import Vehicle

        policy = session.exec(
            select(Policy).where(
                col(Policy.id) == vehicle_in.policy_id, col(Policy.deleted_at).is_(None)
            )
        ).first()
        if policy is None:
            raise PolicyNotFoundError("Policy not found")

        product = session.get(Product, policy.product_id) if policy.product_id else None
        if not PolicyService.is_motor_product(product):
            raise PolicyValidationError(
                "Vehicles can only be attached to Motor policies"
            )

        db_vehicle = Vehicle.model_validate(vehicle_in)
        session.add(db_vehicle)
        session.commit()
        session.refresh(db_vehicle)
        return db_vehicle

    @staticmethod
    def get_vehicle(*, session: Session, vehicle_id: uuid.UUID) -> Any:
        from app.models import Vehicle

        return session.exec(
            select(Vehicle).where(
                col(Vehicle.id) == vehicle_id, col(Vehicle.deleted_at).is_(None)
            )
        ).first()

    @staticmethod
    def get_vehicle_or_raise(*, session: Session, vehicle_id: uuid.UUID) -> Any:
        vehicle = PolicyService.get_vehicle(session=session, vehicle_id=vehicle_id)
        if vehicle is None:
            raise PolicyNotFoundError("Vehicle not found")
        return vehicle

    @staticmethod
    def list_vehicles(
        *,
        session: Session,
        skip: int = 0,
        limit: int = 100,
        policy_id: uuid.UUID | None = None,
    ) -> tuple[list[Any], int]:
        from app.models import Vehicle

        base = select(Vehicle).where(Vehicle.deleted_at.is_(None))  # type: ignore[union-attr]
        if policy_id is not None:
            base = base.where(Vehicle.policy_id == policy_id)
        count = session.exec(select(func.count()).select_from(base.subquery())).one()
        items = list(session.exec(base.offset(skip).limit(limit)).all())
        return items, count

    @staticmethod
    def update_vehicle(
        *, session: Session, vehicle_id: uuid.UUID, vehicle_in: Any
    ) -> Any:
        vehicle = PolicyService.get_vehicle_or_raise(
            session=session, vehicle_id=vehicle_id
        )
        update_data = vehicle_in.model_dump(exclude_unset=True)
        vehicle.sqlmodel_update(update_data)
        session.add(vehicle)
        session.commit()
        session.refresh(vehicle)
        return vehicle

    @staticmethod
    def delete_vehicle(*, session: Session, vehicle_id: uuid.UUID) -> None:
        vehicle = PolicyService.get_vehicle_or_raise(
            session=session, vehicle_id=vehicle_id
        )
        vehicle.deleted_at = get_datetime_utc()
        session.add(vehicle)
        session.commit()


@dataclass(frozen=True)
class ActivePolicyExpiration:
    """Single-query projection of an active policy's latest RiskNote expiration."""

    policy: Policy
    client_name: str
    coverage_end: date
    days_left: int


policy_service = PolicyService()
