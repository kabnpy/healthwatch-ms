import re
import uuid
from typing import Any

from sqlmodel import Session, func, select

from app.models import (
    AgencyProfile,
    AgencyProfileUpdate,
    SecurityAuditLog,
    User,
    get_datetime_utc,
)

PREFIX_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,16}$")


class AgencyProfileValidationError(ValueError):
    """Raised when agency profile configuration fails validation."""


class AgencyProfileService:
    """Owns agency installation configuration and security audit logging."""

    SINGLETON_KEY = "default"

    @classmethod
    def default_snapshot(cls) -> dict[str, Any]:
        return {
            "agency_name": "Insurance Agency",
            "legal_name": "Insurance Agency",
            "tagline": "Licensed Insurance Agency",
            "physical_address": None,
            "postal_address": None,
            "phone": None,
            "email": None,
            "accounts_email": None,
            "operations_email": None,
            "kra_pin": None,
            "ira_registration": None,
            "mpesa_paybill": None,
            "bank_name": None,
            "bank_branch": None,
            "bank_account_name": None,
            "bank_account_number": None,
            "bank_swift_code": None,
            "risk_note_prefix": "RN",
            "invoice_prefix": "INV",
            "credit_note_prefix": "CN",
            "quotation_prefix": "QT",
            "claim_prefix": "CLM",
            "receipt_prefix": "RCP",
            "default_reminder_days": 30,
            "expiry_horizon_days": [30, 60, 90],
            "currency": "KES",
            "business_timezone": "Africa/Nairobi",
        }

    @classmethod
    def get_profile(cls, session: Session) -> AgencyProfile:
        profile = session.exec(
            select(AgencyProfile).where(
                AgencyProfile.singleton_key == cls.SINGLETON_KEY
            )
        ).first()
        if profile is None:
            return AgencyProfile(singleton_key=cls.SINGLETON_KEY)
        return profile

    @classmethod
    def to_document_snapshot(cls, profile: AgencyProfile | None) -> dict[str, Any]:
        if profile is None:
            return cls.default_snapshot()
        return {
            "agency_name": profile.agency_name or "Insurance Agency",
            "legal_name": profile.legal_name
            or profile.agency_name
            or "Insurance Agency",
            "tagline": profile.tagline or "Licensed Insurance Agency",
            "physical_address": profile.physical_address,
            "postal_address": profile.postal_address,
            "phone": profile.phone,
            "email": profile.email,
            "accounts_email": profile.accounts_email or profile.email,
            "operations_email": profile.operations_email or profile.email,
            "kra_pin": profile.kra_pin,
            "ira_registration": profile.ira_registration,
            "mpesa_paybill": profile.mpesa_paybill,
            "bank_name": profile.bank_name,
            "bank_branch": profile.bank_branch,
            "bank_account_name": profile.bank_account_name,
            "bank_account_number": profile.bank_account_number,
            "bank_swift_code": profile.bank_swift_code,
            "risk_note_prefix": profile.risk_note_prefix or "RN",
            "invoice_prefix": profile.invoice_prefix or "INV",
            "credit_note_prefix": profile.credit_note_prefix or "CN",
            "quotation_prefix": profile.quotation_prefix or "QT",
            "claim_prefix": profile.claim_prefix or "CLM",
            "receipt_prefix": profile.receipt_prefix or "RCP",
            "default_reminder_days": profile.default_reminder_days or 30,
            "expiry_horizon_days": list(profile.expiry_horizon_days or [30, 60, 90]),
            "currency": profile.currency or "KES",
            "business_timezone": profile.business_timezone or "Africa/Nairobi",
        }

    @classmethod
    def _validate_update(cls, update_data: dict[str, Any]) -> None:
        if "agency_name" in update_data:
            name = (update_data["agency_name"] or "").strip()
            if not name:
                raise AgencyProfileValidationError("Agency name cannot be empty.")
            update_data["agency_name"] = name

        for prefix_field in (
            "risk_note_prefix",
            "invoice_prefix",
            "credit_note_prefix",
            "quotation_prefix",
            "claim_prefix",
            "receipt_prefix",
        ):
            if prefix_field in update_data and update_data[prefix_field] is not None:
                cleaned = update_data[prefix_field].strip().upper()
                if not PREFIX_PATTERN.match(cleaned):
                    raise AgencyProfileValidationError(
                        f"{prefix_field} must be 1-16 alphanumeric, hyphen, or underscore characters."
                    )
                update_data[prefix_field] = cleaned

        if (
            "expiry_horizon_days" in update_data
            and update_data["expiry_horizon_days"] is not None
        ):
            horizons = sorted({int(d) for d in update_data["expiry_horizon_days"]})
            if not horizons or any(d <= 0 or d > 365 for d in horizons):
                raise AgencyProfileValidationError(
                    "expiry_horizon_days must contain positive integers between 1 and 365."
                )
            update_data["expiry_horizon_days"] = horizons

    @classmethod
    def update_profile(
        cls,
        *,
        session: Session,
        profile_in: AgencyProfileUpdate,
        actor: User,
    ) -> AgencyProfile:
        update_data = profile_in.model_dump(exclude_unset=True)
        cls._validate_update(update_data)

        profile = session.exec(
            select(AgencyProfile).where(
                AgencyProfile.singleton_key == cls.SINGLETON_KEY
            )
        ).first()
        is_new = profile is None
        if profile is None:
            profile = AgencyProfile(singleton_key=cls.SINGLETON_KEY)

        changed_fields: dict[str, dict[str, Any]] = {}
        for field_name, new_value in update_data.items():
            old_value = getattr(profile, field_name, None)
            if old_value != new_value:
                changed_fields[field_name] = {"from": old_value, "to": new_value}
                setattr(profile, field_name, new_value)

        profile.updated_by_id = actor.id
        profile.updated_at = get_datetime_utc()
        session.add(profile)
        session.flush()

        if is_new or changed_fields:
            cls.record_audit_event(
                session=session,
                event_type="agency_profile_updated",
                actor=actor,
                target_type="AgencyProfile",
                target_id=str(profile.id),
                details={"changed_fields": changed_fields, "created": is_new},
                commit=False,
            )

        session.commit()
        session.refresh(profile)
        return profile

    @classmethod
    def record_audit_event(
        cls,
        *,
        session: Session,
        event_type: str,
        actor: User | None,
        target_type: str,
        target_id: str | None = None,
        details: dict[str, Any] | None = None,
        commit: bool = True,
    ) -> SecurityAuditLog:
        entry = SecurityAuditLog(
            event_type=event_type,
            actor_id=actor.id if actor else None,
            actor_email=actor.email if actor else None,
            target_type=target_type,
            target_id=target_id,
            details=details or {},
            created_at=get_datetime_utc(),
        )
        session.add(entry)
        if commit:
            session.commit()
            session.refresh(entry)
        return entry

    @classmethod
    def list_audit_logs(
        cls,
        *,
        session: Session,
        skip: int = 0,
        limit: int = 100,
        event_type: str | None = None,
        target_type: str | None = None,
    ) -> tuple[list[SecurityAuditLog], int]:
        stmt = select(SecurityAuditLog)
        count_stmt = select(func.count()).select_from(SecurityAuditLog)
        if event_type:
            stmt = stmt.where(SecurityAuditLog.event_type == event_type)
            count_stmt = count_stmt.where(SecurityAuditLog.event_type == event_type)
        if target_type:
            stmt = stmt.where(SecurityAuditLog.target_type == target_type)
            count_stmt = count_stmt.where(SecurityAuditLog.target_type == target_type)

        count = session.exec(count_stmt).one()
        rows = list(
            session.exec(
                stmt.order_by(SecurityAuditLog.created_at.desc())  # type: ignore[attr-defined]
                .offset(skip)
                .limit(limit)
            ).all()
        )
        return rows, count

    @classmethod
    def get_prefix(cls, session: Session, field_name: str, default: str) -> str:
        profile = session.exec(
            select(AgencyProfile).where(
                AgencyProfile.singleton_key == cls.SINGLETON_KEY
            )
        ).first()
        if profile is None:
            return default
        value = getattr(profile, field_name, None)
        return str(value).strip().upper() if value else default


def generate_prefixed_reference(prefix: str, suffix_len: int = 8) -> str:
    """Generate a prefixed document reference using the configured agency prefix."""
    cleaned = (prefix or "DOC").strip().upper()
    return f"{cleaned}-{uuid.uuid4().hex[:suffix_len].upper()}"
