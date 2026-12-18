import uuid
from typing import Any

from sqlmodel import Session

from app.models import Document, DocumentEntityType, DocumentType


def decision_evidence(
    db: Session, renewal_id: uuid.UUID | str, target: str
) -> dict[str, Any]:
    kind = {
        "client_invited": DocumentType.CARRIER_RENEWAL_NOTICE,
        "paid": DocumentType.INSURER_RECEIPT,
        "completed": DocumentType.POLICY_SCHEDULE,
    }.get(target)
    if not kind:
        return {}
    doc = Document(
        entity_id=uuid.UUID(str(renewal_id)),
        entity_type=DocumentEntityType.RENEWAL,
        document_type=kind,
        file_path=f"fixtures/{kind.value}.pdf",
    )
    db.add(doc)
    db.commit()
    return {
        "document_id": str(doc.id),
        "confirmed": True,
        "decision_note": "Client instructed renewal. Full receipt R12 verified."
        if target == "paid"
        else "Insurer confirmed retained rate by phone, 12 December, contact J.",
    }
