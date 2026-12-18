"""Phase 2 service: enquiry intake, party relationships, idempotent imports, unified search, and KYC evidence."""

import re
import uuid
from datetime import date

from pydantic import BaseModel, Field
from sqlmodel import Session, or_, select

from app.models import (
    Activity,
    ActivityType,
    Client,
    ClientRelationship,
    ClientRelationshipCreate,
    ClientRelationshipPublic,
    ClientStatus,
    Document,
    KycEvidenceItem,
    KycEvidenceItemCreate,
    KycEvidenceItemPublic,
    KycEvidenceItemUpdate,
    KycReadinessPublic,
    KycStatus,
    PartyRelationshipRole,
    Policy,
    User,
    UserRole,
    Vehicle,
    get_datetime_utc,
    get_nairobi_today,
)
from app.services.agency_profile import AgencyProfileService


class ClientIntakeError(Exception):
    """Base error for client intake, relationship, and KYC workflows."""


class ClientIntakeNotFoundError(ClientIntakeError):
    """Raised when a client, relationship, or KYC item does not exist."""


class ClientIntakeConflictError(ClientIntakeError):
    """Raised when a duplicate relationship or conflict occurs."""


class ClientIntakeValidationError(ClientIntakeError):
    """Raised when intake, import, or KYC state transitions are invalid."""


class ClientIntakeAccessDeniedError(PermissionError):
    """Raised when a user lacks permission to access or verify KYC evidence."""


class ClientImportRow(BaseModel):
    source_reference: str | None = None
    client_type: str = "Individual"
    name: str | None = None
    kra_pin: str | None = None
    phone: str | None = None
    email: str | None = None
    physical_address: str | None = None
    enquiry_purpose: str | None = None
    related_to_source_reference: str | None = None
    relationship_role: PartyRelationshipRole | None = None
    resolution: str = "auto"  # auto | create | link_existing | skip
    link_client_id: uuid.UUID | None = None


class ClientImportPreviewItem(BaseModel):
    row_index: int
    source_reference: str | None = None
    name: str | None = None
    status: str  # valid_new | exact_match | possible_duplicate | malformed
    errors: list[str] = Field(default_factory=list)
    matched_client_id: uuid.UUID | None = None
    duplicate_candidate_ids: list[uuid.UUID] = Field(default_factory=list)


class ClientImportPreviewResult(BaseModel):
    total_rows: int
    valid_new: int
    exact_matches: int
    possible_duplicates: int
    malformed: int
    rows: list[ClientImportPreviewItem]


class ClientImportCommitResult(BaseModel):
    created_count: int
    matched_existing_count: int
    skipped_count: int
    relationships_created: int
    client_ids: list[uuid.UUID]


def _normalize_phone(phone: str | None) -> str:
    if not phone:
        return ""
    digits = re.sub(r"\D+", "", phone)
    if digits.startswith("254") and len(digits) == 12:
        return "0" + digits[3:]
    return digits


def _effective_kyc_status(
    item: KycEvidenceItem, *, as_of: date | None = None
) -> KycStatus:
    today = as_of or get_nairobi_today()
    if (
        item.status == KycStatus.VERIFIED
        and item.expires_at is not None
        and item.expires_at < today
    ):
        return KycStatus.EXPIRED
    return item.status


def _to_kyc_public(
    item: KycEvidenceItem, *, as_of: date | None = None
) -> KycEvidenceItemPublic:
    data = item.model_dump()
    data["effective_status"] = _effective_kyc_status(item, as_of=as_of)
    return KycEvidenceItemPublic.model_validate(data)


class ClientIntakeService:
    """Owns enquiry intake, party relationships, idempotent imports, search, and KYC."""

    # ==========================================
    # Access Control
    # ==========================================

    @staticmethod
    def assert_kyc_permission(
        *,
        session: Session,
        user: User,
        client_id: uuid.UUID,
        action: str,
    ) -> None:
        is_admin = user.is_superuser or user.role == UserRole.ADMIN
        if is_admin or user.can_access_kyc:
            return
        AgencyProfileService.record_audit_event(
            session=session,
            event_type="sensitive_kyc_denied",
            actor=user,
            target_type="Client",
            target_id=str(client_id),
            details={"action": action},
        )
        raise ClientIntakeAccessDeniedError(
            "User lacks KYC access permission for this operation."
        )

    # ==========================================
    # Unified Search
    # ==========================================

    @staticmethod
    def search_clients(
        *,
        session: Session,
        query: str,
        limit: int = 50,
    ) -> list[Client]:
        """Search clients by name, phone, KRA PIN, policy number, or vehicle registration."""
        cleaned = (query or "").strip()
        if not cleaned:
            return []
        pattern = f"%{cleaned}%"

        # Direct client matches
        direct_ids = set(
            session.exec(
                select(Client.id).where(
                    Client.deleted_at.is_(None),
                    or_(
                        Client.name.ilike(pattern),  # type: ignore[union-attr]
                        Client.phone.ilike(pattern),  # type: ignore[union-attr]
                        Client.kra_pin.ilike(pattern),  # type: ignore[union-attr]
                        Client.source_reference.ilike(pattern),  # type: ignore[union-attr]
                    ),
                )
            ).all()
        )

        # Policy number matches
        policy_client_ids = set(
            session.exec(
                select(Policy.client_id).where(
                    Policy.deleted_at.is_(None),
                    Policy.policy_number.ilike(pattern),  # type: ignore[union-attr]
                )
            ).all()
        )

        # Vehicle registration matches -> policy -> client
        vehicle_policy_ids = list(
            session.exec(
                select(Vehicle.policy_id).where(
                    Vehicle.deleted_at.is_(None),
                    Vehicle.registration_number.ilike(pattern),  # type: ignore[union-attr]
                )
            ).all()
        )
        vehicle_client_ids: set[uuid.UUID] = set()
        if vehicle_policy_ids:
            vehicle_client_ids = set(
                session.exec(
                    select(Policy.client_id).where(
                        Policy.id.in_(vehicle_policy_ids),  # type: ignore[attr-defined]
                        Policy.deleted_at.is_(None),
                    )
                ).all()
            )

        all_ids = direct_ids | policy_client_ids | vehicle_client_ids
        if not all_ids:
            return []

        return list(
            session.exec(
                select(Client)
                .where(
                    Client.id.in_(list(all_ids)),  # type: ignore[attr-defined]
                    Client.deleted_at.is_(None),
                )
                .order_by(Client.name)
                .limit(limit)
            ).all()
        )

    # ==========================================
    # Party Relationships
    # ==========================================

    @staticmethod
    def list_relationships(
        *, session: Session, client_id: uuid.UUID
    ) -> list[ClientRelationshipPublic]:
        rows = list(
            session.exec(
                select(ClientRelationship).where(
                    ClientRelationship.client_id == client_id,
                    ClientRelationship.deleted_at.is_(None),
                )
            ).all()
        )
        result: list[ClientRelationshipPublic] = []
        for rel in rows:
            related = session.get(Client, rel.related_client_id)
            data = rel.model_dump()
            data["related_client_name"] = related.name if related else None
            data["related_client_type"] = related.client_type if related else None
            result.append(ClientRelationshipPublic.model_validate(data))
        return result

    @staticmethod
    def create_relationship(
        *,
        session: Session,
        client_id: uuid.UUID,
        rel_in: ClientRelationshipCreate,
        actor: User,
    ) -> ClientRelationshipPublic:
        if client_id == rel_in.related_client_id:
            raise ClientIntakeValidationError("A client cannot be linked to itself.")
        client = session.get(Client, client_id)
        if not client or client.deleted_at is not None:
            raise ClientIntakeNotFoundError("Client not found.")
        related = session.get(Client, rel_in.related_client_id)
        if not related or related.deleted_at is not None:
            raise ClientIntakeNotFoundError("Related client not found.")

        existing = session.exec(
            select(ClientRelationship).where(
                ClientRelationship.client_id == client_id,
                ClientRelationship.related_client_id == rel_in.related_client_id,
                ClientRelationship.relationship_role == rel_in.relationship_role,
                ClientRelationship.deleted_at.is_(None),
            )
        ).first()
        if existing:
            raise ClientIntakeConflictError(
                "This relationship role already exists between these clients."
            )

        rel = ClientRelationship(
            client_id=client_id,
            related_client_id=rel_in.related_client_id,
            relationship_role=rel_in.relationship_role,
            notes=rel_in.notes,
            created_by_id=actor.id,
        )
        session.add(rel)
        session.commit()
        session.refresh(rel)

        data = rel.model_dump()
        data["related_client_name"] = related.name
        data["related_client_type"] = related.client_type
        return ClientRelationshipPublic.model_validate(data)

    @staticmethod
    def delete_relationship(
        *, session: Session, client_id: uuid.UUID, relationship_id: uuid.UUID
    ) -> None:
        rel = session.get(ClientRelationship, relationship_id)
        if not rel or rel.client_id != client_id or rel.deleted_at is not None:
            raise ClientIntakeNotFoundError("Relationship not found.")
        rel.deleted_at = get_datetime_utc()
        session.add(rel)
        session.commit()

    # ==========================================
    # Repeatable Import Preview & Commit
    # ==========================================

    @staticmethod
    def preview_import(
        *, session: Session, rows: list[ClientImportRow]
    ) -> ClientImportPreviewResult:
        existing_clients = list(
            session.exec(select(Client).where(Client.deleted_at.is_(None))).all()
        )
        by_source_ref = {
            c.source_reference.strip().lower(): c
            for c in existing_clients
            if c.source_reference
        }
        by_kra_pin = {
            c.kra_pin.strip().upper(): c for c in existing_clients if c.kra_pin
        }
        by_phone: dict[str, list[Client]] = {}
        by_name: dict[str, list[Client]] = {}
        for c in existing_clients:
            norm_phone = _normalize_phone(c.phone)
            if norm_phone:
                by_phone.setdefault(norm_phone, []).append(c)
            norm_name = c.name.strip().lower()
            by_name.setdefault(norm_name, []).append(c)

        preview_rows: list[ClientImportPreviewItem] = []
        valid_new = exact_matches = possible_duplicates = malformed = 0

        for idx, row in enumerate(rows):
            errors: list[str] = []
            name = (row.name or "").strip()
            phone = (row.phone or "").strip()
            if not name:
                errors.append("Missing required name.")
            if not phone:
                errors.append("Missing required phone.")

            if errors:
                malformed += 1
                preview_rows.append(
                    ClientImportPreviewItem(
                        row_index=idx,
                        source_reference=row.source_reference,
                        name=row.name,
                        status="malformed",
                        errors=errors,
                    )
                )
                continue

            # Exact match on source_reference or KRA PIN
            matched: Client | None = None
            if row.source_reference:
                matched = by_source_ref.get(row.source_reference.strip().lower())
            if matched is None and row.kra_pin:
                matched = by_kra_pin.get(row.kra_pin.strip().upper())

            if matched is not None:
                exact_matches += 1
                preview_rows.append(
                    ClientImportPreviewItem(
                        row_index=idx,
                        source_reference=row.source_reference,
                        name=name,
                        status="exact_match",
                        matched_client_id=matched.id,
                    )
                )
                continue

            # Possible duplicate on normalized phone or exact case-insensitive name
            candidates: dict[uuid.UUID, Client] = {}
            norm_phone = _normalize_phone(phone)
            if norm_phone and norm_phone in by_phone:
                for c in by_phone[norm_phone]:
                    candidates[c.id] = c
            if name.lower() in by_name:
                for c in by_name[name.lower()]:
                    candidates[c.id] = c

            if candidates:
                possible_duplicates += 1
                preview_rows.append(
                    ClientImportPreviewItem(
                        row_index=idx,
                        source_reference=row.source_reference,
                        name=name,
                        status="possible_duplicate",
                        duplicate_candidate_ids=list(candidates.keys()),
                    )
                )
                continue

            valid_new += 1
            preview_rows.append(
                ClientImportPreviewItem(
                    row_index=idx,
                    source_reference=row.source_reference,
                    name=name,
                    status="valid_new",
                )
            )

        return ClientImportPreviewResult(
            total_rows=len(rows),
            valid_new=valid_new,
            exact_matches=exact_matches,
            possible_duplicates=possible_duplicates,
            malformed=malformed,
            rows=preview_rows,
        )

    @classmethod
    def commit_import(
        cls,
        *,
        session: Session,
        rows: list[ClientImportRow],
        actor: User,
    ) -> ClientImportCommitResult:
        preview = cls.preview_import(session=session, rows=rows)
        created_count = 0
        matched_existing_count = 0
        skipped_count = 0
        relationships_created = 0
        client_ids: list[uuid.UUID] = []
        source_ref_to_client_id: dict[str, uuid.UUID] = {}

        # Pre-seed source_ref map with existing clients
        for existing in session.exec(
            select(Client).where(
                Client.deleted_at.is_(None),
                Client.source_reference.is_not(None),  # type: ignore[union-attr]
            )
        ).all():
            if existing.source_reference:
                source_ref_to_client_id[existing.source_reference.strip().lower()] = (
                    existing.id
                )

        for row, item in zip(rows, preview.rows, strict=True):
            if item.status == "malformed" or row.resolution == "skip":
                skipped_count += 1
                continue

            if item.status == "exact_match" and item.matched_client_id is not None:
                matched_existing_count += 1
                client_ids.append(item.matched_client_id)
                if row.source_reference:
                    source_ref_to_client_id[row.source_reference.strip().lower()] = (
                        item.matched_client_id
                    )
                continue

            if item.status == "possible_duplicate":
                if row.resolution == "link_existing":
                    target_id = row.link_client_id or (
                        item.duplicate_candidate_ids[0]
                        if item.duplicate_candidate_ids
                        else None
                    )
                    if target_id is not None:
                        matched_existing_count += 1
                        client_ids.append(target_id)
                        if row.source_reference:
                            source_ref_to_client_id[
                                row.source_reference.strip().lower()
                            ] = target_id
                        continue
                if row.resolution != "create":
                    # Default safe behavior: do not duplicate possible duplicates unless explicitly resolved
                    skipped_count += 1
                    continue

            # Create new client (never confers KYC verification)
            new_client = Client(
                client_type=row.client_type or "Individual",
                status=ClientStatus.ACTIVE if row.kra_pin else ClientStatus.ENQUIRY,
                name=(row.name or "").strip(),
                kra_pin=row.kra_pin.strip().upper() if row.kra_pin else None,
                phone=(row.phone or "").strip(),
                email=row.email,
                physical_address=row.physical_address,
                enquiry_purpose=row.enquiry_purpose,
                source_reference=(
                    row.source_reference.strip() if row.source_reference else None
                ),
            )
            session.add(new_client)
            session.flush()
            created_count += 1
            client_ids.append(new_client.id)
            if new_client.source_reference:
                source_ref_to_client_id[new_client.source_reference.lower()] = (
                    new_client.id
                )

        # Second pass: create relationships referenced by source_reference
        for row in rows:
            if (
                row.source_reference
                and row.related_to_source_reference
                and row.relationship_role
            ):
                src_id = source_ref_to_client_id.get(
                    row.source_reference.strip().lower()
                )
                tgt_id = source_ref_to_client_id.get(
                    row.related_to_source_reference.strip().lower()
                )
                if src_id and tgt_id and src_id != tgt_id:
                    exists = session.exec(
                        select(ClientRelationship).where(
                            ClientRelationship.client_id == tgt_id,
                            ClientRelationship.related_client_id == src_id,
                            ClientRelationship.relationship_role
                            == row.relationship_role,
                            ClientRelationship.deleted_at.is_(None),
                        )
                    ).first()
                    if not exists:
                        session.add(
                            ClientRelationship(
                                client_id=tgt_id,
                                related_client_id=src_id,
                                relationship_role=row.relationship_role,
                                created_by_id=actor.id,
                            )
                        )
                        relationships_created += 1

        session.commit()
        return ClientImportCommitResult(
            created_count=created_count,
            matched_existing_count=matched_existing_count,
            skipped_count=skipped_count,
            relationships_created=relationships_created,
            client_ids=client_ids,
        )

    # ==========================================
    # KYC Evidence & Follow-up Management
    # ==========================================

    @staticmethod
    def _ensure_open_followup(
        *,
        session: Session,
        item: KycEvidenceItem,
        actor: User,
    ) -> None:
        """Keep exactly one open follow-up activity for an unresolved KYC item."""
        if item.followup_activity_id is not None:
            existing = session.get(Activity, item.followup_activity_id)
            if existing is not None:
                return
        followup = Activity(
            client_id=item.client_id,
            activity_type=ActivityType.REMINDER,
            body=(
                f"KYC required: {item.label} ({item.requirement_code}) "
                f"for {item.required_for_action}. Status: {item.status.value}."
            ),
            created_by_id=actor.id,
        )
        session.add(followup)
        session.flush()
        item.followup_activity_id = followup.id

    @staticmethod
    def _close_followup(
        *, session: Session, item: KycEvidenceItem, actor: User
    ) -> None:
        if item.followup_activity_id is None:
            return
        resolution = Activity(
            client_id=item.client_id,
            activity_type=ActivityType.SYSTEM,
            body=f"KYC resolved and verified: {item.label} ({item.requirement_code}).",
            created_by_id=actor.id,
        )
        session.add(resolution)
        item.followup_activity_id = None

    @classmethod
    def list_kyc_items(
        cls,
        *,
        session: Session,
        client_id: uuid.UUID,
        user: User,
    ) -> list[KycEvidenceItemPublic]:
        cls.assert_kyc_permission(
            session=session, user=user, client_id=client_id, action="list_kyc"
        )
        rows = list(
            session.exec(
                select(KycEvidenceItem).where(
                    KycEvidenceItem.client_id == client_id,
                    KycEvidenceItem.deleted_at.is_(None),
                )
            ).all()
        )
        return [_to_kyc_public(row) for row in rows]

    @classmethod
    def create_kyc_item(
        cls,
        *,
        session: Session,
        client_id: uuid.UUID,
        item_in: KycEvidenceItemCreate,
        actor: User,
    ) -> KycEvidenceItemPublic:
        cls.assert_kyc_permission(
            session=session, user=actor, client_id=client_id, action="create_kyc"
        )
        client = session.get(Client, client_id)
        if not client or client.deleted_at is not None:
            raise ClientIntakeNotFoundError("Client not found.")

        if item_in.source == "import" and item_in.status == KycStatus.VERIFIED:
            raise ClientIntakeValidationError(
                "Imported KYC records cannot be marked verified automatically."
            )
        if item_in.status == KycStatus.VERIFIED and item_in.document_id is None:
            raise ClientIntakeValidationError(
                "A supporting document must be attached to verify KYC evidence."
            )
        if item_in.document_id is not None:
            doc = session.get(Document, item_in.document_id)
            if doc is None:
                raise ClientIntakeNotFoundError("Supporting document not found.")

        item = KycEvidenceItem(
            client_id=client_id,
            requirement_code=item_in.requirement_code.strip().lower(),
            label=item_in.label.strip(),
            scope=item_in.scope.strip(),
            required_for_action=item_in.required_for_action.strip().lower(),
            status=item_in.status,
            source=item_in.source,
            document_id=item_in.document_id,
            expires_at=item_in.expires_at,
            verified_by_id=(actor.id if item_in.status == KycStatus.VERIFIED else None),
            verified_at=(
                get_datetime_utc() if item_in.status == KycStatus.VERIFIED else None
            ),
        )
        session.add(item)
        session.flush()

        if _effective_kyc_status(item) != KycStatus.VERIFIED:
            cls._ensure_open_followup(session=session, item=item, actor=actor)

        session.commit()
        session.refresh(item)
        return _to_kyc_public(item)

    @classmethod
    def update_kyc_item(
        cls,
        *,
        session: Session,
        client_id: uuid.UUID,
        item_id: uuid.UUID,
        item_in: KycEvidenceItemUpdate,
        actor: User,
    ) -> KycEvidenceItemPublic:
        cls.assert_kyc_permission(
            session=session, user=actor, client_id=client_id, action="update_kyc"
        )
        item = session.get(KycEvidenceItem, item_id)
        if not item or item.client_id != client_id or item.deleted_at is not None:
            raise ClientIntakeNotFoundError("KYC evidence item not found.")

        update_data = item_in.model_dump(exclude_unset=True)
        new_source = update_data.get("source", item.source)
        new_status = update_data.get("status", item.status)
        new_doc_id = update_data.get("document_id", item.document_id)
        new_reason = update_data.get("rejection_reason", item.rejection_reason)

        if new_source == "import" and new_status == KycStatus.VERIFIED:
            raise ClientIntakeValidationError(
                "Imported KYC records cannot confer verification."
            )

        if new_doc_id is not None and session.get(Document, new_doc_id) is None:
            raise ClientIntakeNotFoundError("Supporting document not found.")

        if new_status == KycStatus.REJECTED and not (new_reason or "").strip():
            raise ClientIntakeValidationError(
                "A rejection reason is required when rejecting KYC evidence."
            )

        if new_status == KycStatus.VERIFIED:
            if new_doc_id is None:
                raise ClientIntakeValidationError(
                    "Attach supporting evidence before marking KYC verified."
                )
            item.verified_by_id = actor.id
            item.verified_at = get_datetime_utc()
            item.rejection_reason = None
        else:
            if "rejection_reason" in update_data:
                item.rejection_reason = new_reason
            if new_status in (
                KycStatus.MISSING,
                KycStatus.COLLECTED,
                KycStatus.REJECTED,
            ):
                item.verified_by_id = None
                item.verified_at = None

        item.status = new_status
        item.source = new_source
        item.document_id = new_doc_id
        if "expires_at" in update_data:
            item.expires_at = update_data["expires_at"]
        item.updated_at = get_datetime_utc()

        if _effective_kyc_status(item) == KycStatus.VERIFIED:
            cls._close_followup(session=session, item=item, actor=actor)
        else:
            cls._ensure_open_followup(session=session, item=item, actor=actor)

        session.add(item)
        session.commit()
        session.refresh(item)
        return _to_kyc_public(item)

    @classmethod
    def evaluate_readiness(
        cls,
        *,
        session: Session,
        client_id: uuid.UUID,
        action: str = "placement",
        as_of: date | None = None,
    ) -> KycReadinessPublic:
        rows = list(
            session.exec(
                select(KycEvidenceItem).where(
                    KycEvidenceItem.client_id == client_id,
                    KycEvidenceItem.required_for_action == action.strip().lower(),
                    KycEvidenceItem.deleted_at.is_(None),
                )
            ).all()
        )
        public_rows = [_to_kyc_public(r, as_of=as_of) for r in rows]
        blocking = [r for r in public_rows if r.effective_status != KycStatus.VERIFIED]
        return KycReadinessPublic(
            client_id=client_id,
            action=action.strip().lower(),
            ready=len(blocking) == 0,
            blocking_items=blocking,
            total_required=len(public_rows),
        )

    @classmethod
    def assert_action_allowed(
        cls,
        *,
        session: Session,
        client_id: uuid.UUID,
        action: str = "placement",
        as_of: date | None = None,
    ) -> None:
        readiness = cls.evaluate_readiness(
            session=session, client_id=client_id, action=action, as_of=as_of
        )
        if not readiness.ready:
            codes = ", ".join(
                f"{b.requirement_code} ({b.effective_status.value})"
                for b in readiness.blocking_items
            )
            raise ClientIntakeValidationError(
                f"Action '{action}' blocked by incomplete or expired KYC evidence: {codes}"
            )
