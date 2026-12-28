"""Phase 7 release checks (R6, R8, T8): renewal comparison, branded invitation, successor PolicyTerm creation, claims term-at-loss, declined closure without repairs, and medical claim privacy."""

from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import (
    Client,
    DocumentEntityType,
    DocumentType,
    Insurer,
    Policy,
    PolicyTerm,
    PolicyTermStatus,
    Product,
    UserCreate,
    UserRole,
)
from app.services.user import user_service
from tests.utils.user import user_authentication_headers
from tests.utils.utils import random_email, random_lower_string


def test_r6_healthwatch_renewal_comparison_invitation_and_successor_term(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """R6 HealthWatch case: expiring motor 60k -> carrier notice 70k -> negotiated 60k -> comparison marks omitted courtesy car unknown -> branded invitation -> successor PolicyTerm."""
    tag = random_lower_string()[:6]
    ins = Insurer(name=f"HW Renewal Carrier {tag}")
    db.add(ins)
    db.flush()
    prod = Product(
        insurer_id=ins.id, name=f"Motor Comp {tag}", class_of_insurance="Motor"
    )
    db.add(prod)
    db.flush()
    cl = Client(
        name=f"HW Motor Client {tag}",
        kra_pin=f"A13{tag.upper()}3Z",
        phone="+254710000111",
    )
    db.add(cl)
    db.flush()

    pol = Policy(
        policy_number=f"HW-MOT-{tag.upper()}", client_id=cl.id, product_id=prod.id
    )
    db.add(pol)
    db.flush()
    db.add(
        PolicyTerm(
            policy_id=pol.id,
            term_number=1,
            status=PolicyTermStatus.CONFIRMED,
            coverage_start=date(2025, 1, 1),
            coverage_end=date(2025, 12, 31),
            total_premium=Decimal("60000.00"),
            agreed_cover={"benefits": {"courtesy_car": "Included (10 days)"}},
        )
    )
    db.commit()

    # Initiate renewal
    ren_resp = client.post(
        f"{settings.API_V1_STR}/renewals/",
        headers=superuser_token_headers,
        json={
            "policy_id": str(pol.id),
            "renewal_period_start": "2026-01-01",
            "renewal_period_end": "2026-12-31",
            "previous_premium": "60000.00",
        },
    )
    assert ren_resp.status_code == 201
    ren = ren_resp.json()
    ren_id = ren["id"]

    # Attach carrier notice, insurer receipt, and policy schedule
    def _upload(doc_type: DocumentType, name: str) -> str:
        r = client.post(
            f"{settings.API_V1_STR}/documents/upload",
            headers=superuser_token_headers,
            files={"file": (name, b"%PDF-1.4 evidence", "application/pdf")},
            data={
                "entity_type": DocumentEntityType.RENEWAL.value,
                "entity_id": ren_id,
                "document_type": doc_type.value,
            },
        )
        assert r.status_code == 200
        return r.json()["id"]

    notice_id = _upload(DocumentType.CARRIER_RENEWAL_NOTICE, "notice_70k.pdf")
    receipt_id = _upload(DocumentType.INSURER_RECEIPT, "receipt_60k.pdf")
    schedule_id = _upload(DocumentType.POLICY_SCHEDULE, "schedule_60k.pdf")

    # 1. Carrier received + record proposed 70k
    r1 = client.patch(
        f"{settings.API_V1_STR}/renewals/{ren_id}/transition",
        headers=superuser_token_headers,
        json={
            "target_status": "carrier_received",
            "expected_version": ren["version"],
            "document_id": notice_id,
            "confirmed": True,
            "decision_note": "Carrier proposed KES 70,000",
        },
    )
    assert r1.status_code == 200
    u1 = client.patch(
        f"{settings.API_V1_STR}/renewals/{ren_id}",
        headers=superuser_token_headers,
        json={
            "expected_version": r1.json()["version"],
            "proposed_premium": "70000.00",
        },
    )
    assert u1.status_code == 200

    # Comparison marks omitted courtesy_car as 'unknown'
    comp = client.get(
        f"{settings.API_V1_STR}/renewals/{ren_id}/comparison",
        headers=superuser_token_headers,
    )
    assert comp.status_code == 200
    assert comp.json()["expiring_premium"] == "60000.00"
    assert comp.json()["proposed_premium"] == "70000.00"
    assert comp.json()["benefits"]["courtesy_car"]["expiring"] == "Included (10 days)"
    assert comp.json()["benefits"]["courtesy_car"]["proposed"] == "unknown"

    # 2. Record negotiated KES 60,000 then invite client
    u2 = client.patch(
        f"{settings.API_V1_STR}/renewals/{ren_id}",
        headers=superuser_token_headers,
        json={
            "expected_version": u1.json()["version"],
            "agreed_premium": "60000.00",
        },
    )
    assert u2.status_code == 200
    r2 = client.patch(
        f"{settings.API_V1_STR}/renewals/{ren_id}/transition",
        headers=superuser_token_headers,
        json={
            "target_status": "client_invited",
            "expected_version": u2.json()["version"],
            "document_id": notice_id,
            "confirmed": True,
            "decision_note": "Phone + email agreement retaining KES 60,000",
        },
    )
    assert r2.status_code == 200

    # Preview branded renewal invitation HTML
    inv_html = client.get(
        f"{settings.API_V1_STR}/renewals/{ren_id}/invitation-html",
        headers=superuser_token_headers,
    )
    assert inv_html.status_code == 200
    assert "60,000.00" in inv_html.text
    assert "healthwatch" not in inv_html.text.lower()

    # 3. Paid + Completed -> creates authoritative successor PolicyTerm at KES 60,000!
    unpaid = client.patch(
        f"{settings.API_V1_STR}/renewals/{ren_id}/transition",
        headers=superuser_token_headers,
        json={
            "target_status": "paid",
            "expected_version": r2.json()["version"],
            "document_id": receipt_id,
            "confirmed": True,
            "decision_note": "Uploaded receipt alone",
        },
    )
    assert unpaid.status_code == 400
    verified = client.post(
        f"{settings.API_V1_STR}/settlements/direct-receipts",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "insurer_id": str(ins.id),
            "reference": f"REN-{tag}",
            "payment_date": "2026-01-01",
            "amount": "60000.00",
            "evidence_document_id": receipt_id,
        },
    )
    assert verified.status_code == 200
    r3 = client.patch(
        f"{settings.API_V1_STR}/renewals/{ren_id}/transition",
        headers=superuser_token_headers,
        json={
            "target_status": "paid",
            "expected_version": r2.json()["version"],
            "document_id": receipt_id,
            "confirmed": True,
            "decision_note": "Verified insurer receipt",
        },
    )
    assert r3.status_code == 200

    r4 = client.patch(
        f"{settings.API_V1_STR}/renewals/{ren_id}/transition",
        headers=superuser_token_headers,
        json={
            "target_status": "completed",
            "expected_version": r3.json()["version"],
            "document_id": schedule_id,
            "confirmed": True,
            "decision_note": "Confirmed renewal schedule received",
        },
    )
    assert r4.status_code == 200
    replay = client.patch(
        f"{settings.API_V1_STR}/renewals/{ren_id}/transition",
        headers=superuser_token_headers,
        json={
            "target_status": "completed",
            "expected_version": r3.json()["version"],
            "document_id": schedule_id,
            "confirmed": True,
            "decision_note": "Confirmed renewal schedule received",
        },
    )
    assert replay.status_code == 200
    assert replay.json()["version"] == r4.json()["version"]
    register = client.get(
        f"{settings.API_V1_STR}/reports/t4-payment-register",
        headers=superuser_token_headers,
        params={"client_id": str(cl.id)},
    ).json()
    assert register["total_allocated"] == "60000.00"

    terms = client.get(
        f"{settings.API_V1_STR}/policies/{pol.id}/terms",
        headers=superuser_token_headers,
    ).json()
    assert terms["count"] == 2
    assert terms["data"][-1]["source_type"] == "renewal"
    assert terms["data"][-1]["total_premium"] == "60000.00"


def test_r8_claims_term_at_loss_declined_closure_and_medical_privacy(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """R8: claim resolves term-at-loss, declined claim closes without repairs, medical claim hidden from users without can_access_medical in API and T8."""
    tag = random_lower_string()[:6]
    ins = Insurer(name=f"Claims Carrier {tag}")
    db.add(ins)
    db.flush()
    motor = Product(
        insurer_id=ins.id, name=f"Motor Clm {tag}", class_of_insurance="Motor"
    )
    medical = Product(
        insurer_id=ins.id, name=f"Medical Clm {tag}", class_of_insurance="Medical"
    )
    db.add(motor)
    db.add(medical)
    db.flush()
    cl = Client(
        name=f"Claims Client {tag}",
        kra_pin=f"A14{tag.upper()}4Z",
        phone="+254710000222",
    )
    db.add(cl)
    db.flush()

    pol_motor = Policy(
        policy_number=f"CLM-MOT-{tag.upper()}", client_id=cl.id, product_id=motor.id
    )
    pol_med = Policy(
        policy_number=f"CLM-MED-{tag.upper()}", client_id=cl.id, product_id=medical.id
    )
    db.add(pol_motor)
    db.add(pol_med)
    db.flush()

    t1 = PolicyTerm(
        policy_id=pol_motor.id,
        term_number=1,
        status=PolicyTermStatus.CONFIRMED,
        coverage_start=date(2025, 1, 1),
        coverage_end=date(2025, 12, 31),
        total_premium=Decimal("50000.00"),
        agreed_cover={},
    )
    t2 = PolicyTerm(
        policy_id=pol_motor.id,
        term_number=2,
        status=PolicyTermStatus.CONFIRMED,
        coverage_start=date(2026, 1, 1),
        coverage_end=date(2026, 12, 31),
        total_premium=Decimal("55000.00"),
        agreed_cover={},
    )
    db.add(t1)
    db.add(t2)

    agent_email = random_email()
    agent_pw = f"Pass!{tag}77"
    user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=agent_email,
            password=agent_pw,
            role=UserRole.AGENT,
            can_access_medical=False,
        ),
    )
    db.commit()
    agent_headers = user_authentication_headers(
        client=client, email=agent_email, password=agent_pw
    )

    # 1. Prior-term motor claim (loss date 2025-06-15 -> resolves to term 1, not term 2!)
    c_motor = client.post(
        f"{settings.API_V1_STR}/claims/",
        headers=superuser_token_headers,
        json={
            "claim_number": f"CLM-M-{tag.upper()}",
            "policy_id": str(pol_motor.id),
            "date_of_loss": "2025-06-15",
            "description": "Windscreen crack",
            "carrier_reference": "INS-CLM-001",
            "claimant_name": cl.name,
            "affected_subject": "KDA 123X",
            "next_action": "Await insurer decision",
            "followup_date": "2025-06-25",
        },
    )
    assert c_motor.status_code == 201
    cm_data = c_motor.json()
    assert cm_data["policy_term_id"] == str(t1.id)

    # Decline & close without repairs!
    d1 = client.put(
        f"{settings.API_V1_STR}/claims/{cm_data['id']}",
        headers=superuser_token_headers,
        json={"status": "declined", "insurer_decision": "Excluded wear and tear"},
    )
    assert d1.status_code == 200
    d2 = client.put(
        f"{settings.API_V1_STR}/claims/{cm_data['id']}",
        headers=superuser_token_headers,
        json={"status": "closed", "closure_outcome": "Declined without repairs"},
    )
    assert d2.status_code == 200
    assert d2.json()["closure_outcome"] == "Declined without repairs"

    # 2. Medical claim -> hidden from agent without can_access_medical in GET /claims/{id}, GET /claims/, and T8!
    c_med = client.post(
        f"{settings.API_V1_STR}/claims/",
        headers=superuser_token_headers,
        json={
            "claim_number": f"CLM-H-{tag.upper()}",
            "policy_id": str(pol_med.id),
            "date_of_loss": "2026-02-10",
            "description": "Confidential inpatient admission",
        },
    )
    assert c_med.status_code == 201
    med_id = c_med.json()["id"]

    assert (
        client.get(
            f"{settings.API_V1_STR}/claims/{med_id}", headers=agent_headers
        ).status_code
        == 403
    )

    t8_agent = client.get(
        f"{settings.API_V1_STR}/reports/t8-claims-register",
        headers=agent_headers,
    ).json()
    assert all(r["claim_id"] != med_id for r in t8_agent["rows"])
    assert any(r["claim_id"] == cm_data["id"] for r in t8_agent["rows"])

    t8_admin = client.get(
        f"{settings.API_V1_STR}/reports/t8-claims-register",
        headers=superuser_token_headers,
    ).json()
    assert any(r["claim_id"] == med_id for r in t8_admin["rows"])
