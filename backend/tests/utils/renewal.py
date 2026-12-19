import uuid
from io import BytesIO
from typing import Any

from sqlmodel import Session, select

from app.models import (
    DirectSettlementReceipt,
    DocumentEntityType,
    DocumentType,
    Policy,
    Product,
    Renewal,
    User,
    get_datetime_utc,
    get_nairobi_today,
)
from app.services.document import DocumentService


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
    doc = DocumentService.store_document(
        session=db,
        file=BytesIO(b"%PDF-1.4 synthetic evidence"),
        mime_type="application/pdf",
        commit=False,
        entity_id=uuid.UUID(str(renewal_id)),
        entity_type=DocumentEntityType.RENEWAL,
        document_type=kind,
        filename=f"{kind.value}.pdf",
    )
    if target == "paid":
        renewal = db.get(Renewal, doc.entity_id)
        assert renewal
        policy = db.get(Policy, renewal.policy_id)
        assert policy
        product = db.get(Product, policy.product_id)
        finance = db.exec(select(User).where(User.is_superuser)).first()
        assert product and finance
        db.add(
            DirectSettlementReceipt(
                client_id=policy.client_id,
                insurer_id=product.insurer_id,
                reference=f"R-{doc.id}",
                amount=renewal.agreed_premium,
                payment_date=get_nairobi_today(),
                evidence_document_id=doc.id,
                verified_at=get_datetime_utc(),
                verified_by_id=finance.id,
            )
        )
    db.commit()
    return {
        "document_id": str(doc.id),
        "confirmed": True,
        "decision_note": "Client instructed renewal. Full receipt R12 verified."
        if target == "paid"
        else "Insurer confirmed retained rate by phone, 12 December, contact J.",
    }
