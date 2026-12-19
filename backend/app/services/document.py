import json
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO

from sqlmodel import Session, SQLModel, col, func, select

from app.core.storage import StorageProvider, storage
from app.models import (
    Document,
    DocumentCreate,
    DocumentEntityType,
    DocumentType,
    User,
    UserRole,
)
from app.services.agency_profile import AgencyProfileService

KYC_DOCUMENT_TYPES: frozenset[str] = frozenset(
    {
        DocumentType.KRA_PIN_CERTIFICATE.value,
        DocumentType.NATIONAL_ID_PASSPORT.value,
        DocumentType.CERTIFICATE_OF_INCORPORATION.value,
        DocumentType.UTILITY_BILL.value,
    }
)


class DocumentNotFoundError(LookupError):
    """Raised when a Document record or its physical artifact cannot be found."""


class DocumentValidationError(ValueError):
    """Raised when document input or metadata fails validation."""


class DocumentConflictError(ValueError):
    """Raised when a document operation conflicts with domain invariants (e.g. ADR-0006)."""


class DocumentAccessDeniedError(PermissionError):
    """Raised when a user lacks permission to access a sensitive KYC or medical document."""


@dataclass(frozen=True)
class ResolvedDocumentArtifact:
    """Resolved physical artifact metadata for downloading a Document."""

    path: Path
    media_type: str | None
    filename: str


def _parse_metadata(metadata: dict[str, Any] | str | None) -> dict[str, Any]:
    if metadata is None or metadata == "":
        return {}
    if isinstance(metadata, str):
        try:
            parsed = json.loads(metadata)
        except json.JSONDecodeError as exc:
            raise DocumentValidationError("Invalid metadata JSON") from exc
    else:
        parsed = metadata
    if not isinstance(parsed, dict):
        raise DocumentValidationError("Document metadata must be a JSON object")
    return parsed


class DocumentService:
    """Owns Document persistence, queries, and mutations."""

    @staticmethod
    def verify_entity_exists(
        *,
        session: Session,
        entity_type: str,
        entity_id: uuid.UUID,
    ) -> None:
        """Verify the target domain entity exists before attaching an uploaded Document."""
        from app.models import (
            Claim,
            Client,
            DocumentEntityType,
            PaymentRecord,
            Policy,
            Renewal,
            RiskNote,
            User,
        )

        entity_model_map: dict[DocumentEntityType, type[SQLModel]] = {
            DocumentEntityType.CLIENT: Client,
            DocumentEntityType.POLICY: Policy,
            DocumentEntityType.RENEWAL: Renewal,
            DocumentEntityType.CLAIM: Claim,
            DocumentEntityType.USER: User,
            DocumentEntityType.RISK_NOTE: RiskNote,
            DocumentEntityType.PAYMENT: PaymentRecord,
        }
        try:
            typed_entity = DocumentEntityType(entity_type)
        except ValueError as exc:
            raise DocumentValidationError(
                f"Unsupported entity_type: {entity_type}"
            ) from exc

        model_cls = entity_model_map.get(typed_entity)
        if model_cls is not None and session.get(model_cls, entity_id) is None:
            raise DocumentNotFoundError(f"{typed_entity.value} {entity_id} not found")

    @staticmethod
    def store_document(
        *,
        session: Session,
        file: BinaryIO,
        filename: str,
        entity_type: str,
        entity_id: uuid.UUID,
        document_type: str,
        mime_type: str | None = None,
        metadata: dict[str, Any] | str | None = None,
        folder: str | None = None,
        storage_provider: StorageProvider = storage,
        commit: bool = True,
        verify_entity: bool = False,
    ) -> Document:
        """Save binary to storage and persist Document metadata atomically."""
        if verify_entity:
            DocumentService.verify_entity_exists(
                session=session,
                entity_type=entity_type,
                entity_id=entity_id,
            )
        parsed_metadata = _parse_metadata(metadata)
        target_folder = folder if folder is not None else entity_type.lower()
        relative_path = storage_provider.save_file(
            file,
            filename=filename or "unnamed_file",
            folder=target_folder,
        )

        document_in = DocumentCreate(
            entity_type=DocumentEntityType(entity_type),
            entity_id=entity_id,
            document_type=DocumentType(document_type),
            file_path=relative_path,
            mime_type=mime_type,
            doc_metadata=parsed_metadata,
        )
        db_obj = Document.model_validate(document_in)
        try:
            session.add(db_obj)
            if commit:
                session.commit()
                session.refresh(db_obj)
            else:
                session.flush()
            return db_obj
        except Exception:
            storage_provider.delete_file(relative_path)
            raise

    @staticmethod
    def create_document(*, session: Session, document_in: DocumentCreate) -> Document:
        """Persist a new Document record atomically."""
        db_obj = Document.model_validate(document_in)
        session.add(db_obj)
        session.commit()
        session.refresh(db_obj)
        return db_obj

    @staticmethod
    def resolve_download(
        *,
        session: Session,
        document_id: uuid.UUID,
        storage_provider: StorageProvider = storage,
    ) -> ResolvedDocumentArtifact:
        """Resolve a Document's physical file path, media type, and download filename."""
        document = session.get(Document, document_id)
        if not document:
            raise DocumentNotFoundError("Document not found")

        absolute_path = storage_provider.get_file_path(document.file_path)
        if not storage_provider.exists(document.file_path):
            raise DocumentNotFoundError(
                f"Physical file missing from storage: {document.file_path}"
            )

        meta = document.doc_metadata or {}
        suffix = Path(document.file_path).suffix
        filename = (
            meta.get("filename")
            or meta.get("original_filename")
            or f"{document.document_type}_{document.id}{suffix}"
        )
        return ResolvedDocumentArtifact(
            path=absolute_path,
            media_type=document.mime_type,
            filename=filename,
        )

    @staticmethod
    def classify_sensitivity(
        *,
        session: Session,
        document_type: str,
        entity_type: str,
        entity_id: uuid.UUID,
        doc_metadata: dict[str, Any] | None = None,
    ) -> set[str]:
        """A document may require both medical and KYC permissions."""
        meta = doc_metadata or {}
        requirements = set()
        if document_type in KYC_DOCUMENT_TYPES or meta.get("sensitivity") == "kyc":
            requirements.add("kyc")
        if meta.get("sensitivity") == "medical":
            requirements.add("medical")
        from app.models import Claim, PlacementRequest, Policy, Product, Renewal

        policy: Policy | None = None
        if entity_type == DocumentEntityType.POLICY.value:
            policy = session.get(Policy, entity_id)
        elif entity_type == DocumentEntityType.RENEWAL.value:
            renewal = session.get(Renewal, entity_id)
            if renewal:
                policy = session.get(Policy, renewal.policy_id)
        elif entity_type == DocumentEntityType.CLIENT.value and meta.get(
            "placement_id"
        ):
            try:
                placement_id = uuid.UUID(str(meta["placement_id"]))
            except ValueError:
                requirements.add("medical")
                return requirements
            placement = session.get(PlacementRequest, placement_id)
            product = session.get(Product, placement.product_id) if placement else None
            if product and product.is_medical:
                requirements.add("medical")
        elif entity_type == DocumentEntityType.CLAIM.value:
            claim = session.get(Claim, entity_id)
            if claim is not None:
                policy = session.get(Policy, claim.policy_id)
        if policy is not None and policy.product_id is not None:
            product = session.get(Product, policy.product_id)
            if (
                product is not None
                and "medical" in (product.class_of_insurance or "").lower()
            ):
                requirements.add("medical")
        return requirements

    @classmethod
    def check_user_can_access(
        cls,
        *,
        session: Session,
        user: User,
        document: Document,
        action: str = "read",
        audit: bool = True,
    ) -> None:
        """Enforce KYC and medical document access controls and record audit logs."""
        sensitivity = cls.classify_sensitivity(
            session=session,
            document_type=document.document_type,
            entity_type=document.entity_type,
            entity_id=document.entity_id,
            doc_metadata=document.doc_metadata,
        )
        if not sensitivity:
            return

        is_admin = user.is_superuser or user.role == UserRole.ADMIN
        allowed = is_admin or (
            ("kyc" not in sensitivity or user.can_access_kyc)
            and ("medical" not in sensitivity or user.can_access_medical)
        )
        if not allowed:
            if audit:
                AgencyProfileService.record_audit_event(
                    session=session,
                    event_type="sensitive_document_denied",
                    actor=user,
                    target_type="Document",
                    target_id=str(document.id),
                    details={
                        "sensitivity": ", ".join(sorted(sensitivity)),
                        "action": action,
                        "document_type": document.document_type,
                        "entity_type": document.entity_type,
                        "entity_id": str(document.entity_id),
                    },
                )
            raise DocumentAccessDeniedError(
                f"User lacks {', '.join(sorted(sensitivity)).upper()} document access permission."
            )

        if audit and action in ("read", "download"):
            AgencyProfileService.record_audit_event(
                session=session,
                event_type="sensitive_document_accessed",
                actor=user,
                target_type="Document",
                target_id=str(document.id),
                details={
                    "sensitivity": ", ".join(sorted(sensitivity)),
                    "action": action,
                    "document_type": document.document_type,
                    "entity_type": document.entity_type,
                    "entity_id": str(document.entity_id),
                },
            )

    @staticmethod
    def resolve_resource_id(
        session: Session, resource_type: str, resource_id: uuid.UUID | None
    ) -> uuid.UUID | None:
        """Pin quotation aliases to the exact revision checked and rendered."""
        if resource_type != "quotation" or resource_id is None:
            return resource_id
        from app.models import QuotationOpportunity, QuotationRevision

        if session.get(QuotationRevision, resource_id):
            return resource_id
        opportunity = session.get(QuotationOpportunity, resource_id)
        if not opportunity:
            return None
        if opportunity.accepted_revision_id:
            return opportunity.accepted_revision_id
        return session.exec(
            select(QuotationRevision.id)
            .where(QuotationRevision.opportunity_id == resource_id)
            .order_by(col(QuotationRevision.revision_number).desc())
        ).first()

    @classmethod
    def check_user_can_access_resource(
        cls,
        *,
        session: Session,
        user: User,
        resource_type: str,
        resource_id: uuid.UUID | None,
        action: str = "preview",
    ) -> None:
        """Enforce medical access checks when previewing policy-linked document resources."""
        if resource_id is None or user.is_superuser or user.role == UserRole.ADMIN:
            return
        from app.models import Policy, Product, QuotationRevision, Renewal, RiskNote

        policy: Policy | None = None
        product = None
        if resource_type == "invitation":
            renewal = session.get(Renewal, resource_id)
            if renewal:
                policy = session.get(Policy, renewal.policy_id)
        elif resource_type == "quotation":
            revision_id = cls.resolve_resource_id(session, resource_type, resource_id)
            revision = (
                session.get(QuotationRevision, revision_id) if revision_id else None
            )
            if revision:
                product = session.get(Product, revision.product_id)
        elif resource_type == "risk_note":
            rn = session.get(RiskNote, resource_id)
            if rn and rn.policy_id:
                policy = session.get(Policy, rn.policy_id)
        if policy and policy.product_id:
            product = session.get(Product, policy.product_id)
        if product and product.is_medical and not user.can_access_medical:
            AgencyProfileService.record_audit_event(
                session=session,
                event_type="sensitive_document_denied",
                actor=user,
                target_type=resource_type,
                target_id=str(resource_id),
                details={"sensitivity": "medical", "action": action},
            )
            raise DocumentAccessDeniedError(
                "User lacks MEDICAL document access permission."
            )

    @staticmethod
    def get_document(*, session: Session, document_id: uuid.UUID) -> Document | None:
        """Fetch a Document by primary key."""
        return session.get(Document, document_id)

    @classmethod
    def list_documents(
        cls,
        *,
        session: Session,
        skip: int = 0,
        limit: int = 100,
        entity_id: uuid.UUID | None = None,
        entity_type: str | None = None,
        user: User | None = None,
    ) -> tuple[list[Document], int]:
        """Return paginated Documents matching optional entity filters and user sensitivity scope."""
        statement = select(Document)
        if entity_id:
            statement = statement.where(Document.entity_id == entity_id)
        if entity_type:
            statement = statement.where(Document.entity_type == entity_type)

        if user is None or user.is_superuser or user.role == UserRole.ADMIN:
            count = session.exec(
                select(func.count()).select_from(statement.subquery())
            ).one()
            items = list(session.exec(statement.offset(skip).limit(limit)).all())
            return items, count

        all_items = list(session.exec(statement).all())
        visible: list[Document] = []
        for doc in all_items:
            sensitivity = cls.classify_sensitivity(
                session=session,
                document_type=doc.document_type,
                entity_type=doc.entity_type,
                entity_id=doc.entity_id,
                doc_metadata=doc.doc_metadata,
            )
            if "kyc" in sensitivity and not user.can_access_kyc:
                continue
            if "medical" in sensitivity and not user.can_access_medical:
                continue
            visible.append(doc)
        return visible[skip : skip + limit], len(visible)

    @staticmethod
    def remove_document(
        *,
        session: Session,
        document_id: uuid.UUID,
        storage_provider: StorageProvider = storage,
    ) -> Document:
        """Delete a Document record and its physical file, enforcing ADR-0006."""
        db_document = session.get(Document, document_id, with_for_update=True)
        if not db_document:
            raise DocumentNotFoundError("Document not found")

        from app.models import (
            CommissionEntitlement,
            DirectSettlementReceipt,
            DocumentJob,
            IPFAgreement,
            PaymentRecord,
            PlacementRequest,
            PolicyTerm,
            RenewalDecision,
        )

        for reference in (
            CommissionEntitlement.confirmation_document_id,
            PlacementRequest.carrier_confirmation_document_id,
            DirectSettlementReceipt.evidence_document_id,
            PolicyTerm.evidence_document_id,
        ):
            if session.exec(select(reference).where(reference == document_id)).first():
                raise DocumentConflictError(
                    "Cannot delete linked coverage or settlement evidence."
                )

        if session.exec(
            select(RenewalDecision).where(RenewalDecision.document_id == document_id)
        ).first():
            raise DocumentConflictError(
                "Cannot delete evidence used in a renewal decision"
            )

        if session.exec(
            select(DocumentJob).where(DocumentJob.document_id == document_id)
        ).first():
            raise DocumentConflictError(
                "Cannot delete a document generated by a DocumentJob"
            )

        if session.exec(
            select(PaymentRecord).where(
                PaymentRecord.proof_document_id == document_id,
                col(PaymentRecord.deleted_at).is_(None),
            )
        ).first():
            raise DocumentConflictError(
                "Cannot delete a document referenced by a PaymentRecord"
            )

        if session.exec(
            select(IPFAgreement).where(
                IPFAgreement.commitment_letter_document_id == document_id
            )
        ).first():
            raise DocumentConflictError(
                "Cannot delete a document referenced by an IPFAgreement"
            )

        file_path = db_document.file_path
        session.delete(db_document)
        session.commit()
        storage_provider.delete_file(file_path)
        return db_document
