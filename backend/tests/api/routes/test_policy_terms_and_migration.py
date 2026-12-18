"""Phase 3 release checks (R4a, R4b, T2): authoritative PolicyTerm, boundaries, cancellation/reinstatement gaps, takeover, backfill, and T2 Policy Register."""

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
    Product,
    ProductLine,
    RiskNote,
    RiskNoteStatus,
    TransactionType,
)
from tests.utils.utils import random_lower_string


def _setup_client_and_products(
    db: Session, tag: str
) -> tuple[Client, Insurer, Insurer, Product, Product, Product]:
    ins1 = Insurer(name=f"Carrier One {tag}")
    ins2 = Insurer(name=f"Carrier Two {tag}")
    db.add(ins1)
    db.add(ins2)
    db.flush()

    motor = Product(
        insurer_id=ins1.id,
        name=f"Motor Comp {tag}",
        class_of_insurance="Motor",
        product_line=ProductLine.MOTOR_COMPREHENSIVE,
    )
    domestic = Product(
        insurer_id=ins1.id,
        name=f"Domestic Package {tag}",
        class_of_insurance="Domestic",
        product_line=ProductLine.DOMESTIC_PACKAGE,
    )
    medical = Product(
        insurer_id=ins2.id,
        name=f"Family Medical {tag}",
        class_of_insurance="Medical",
        product_line=ProductLine.MEDICAL,
    )
    db.add(motor)
    db.add(domestic)
    db.add(medical)
    db.flush()

    cl = Client(
        name=f"Term Client {tag}",
        kra_pin=f"A05{tag.upper()}1Z",
        phone="+254722111333",
    )
    db.add(cl)
    db.commit()
    return cl, ins1, ins2, motor, domestic, medical


def test_r4a_one_day_cover_domestic_medical_cancellation_reinstatement_and_carrier_switch(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    """Verify 1-day cover boundaries, domestic & medical terms without slips, cancel/reinstate gap preservation, number history, and linked carrier switch."""
    tag = random_lower_string()[:6]
    cl, _ins1, _ins2, motor, domestic, medical = _setup_client_and_products(db, tag)

    # 1. One-day cover (2026-06-15 inclusive)
    one_day = client.post(
        f"{settings.API_V1_STR}/policies/takeover",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "product_id": str(motor.id),
            "policy_number": f"POL-1DAY-{tag.upper()}",
            "source_reference": f"SRC-1DAY-{tag}",
            "coverage_start": "2026-06-15",
            "coverage_end": "2026-06-15",
            "sum_insured": "1200000.00",
            "total_premium": "2500.00",
            "agreed_cover": {"vehicle": {"registration_number": "KDA100A"}},
        },
    )
    assert one_day.status_code == 200
    one_day_pol_id = one_day.json()["policy_id"]

    # Query before, on, and after the 1-day boundary
    assert (
        client.get(
            f"{settings.API_V1_STR}/policies/{one_day_pol_id}/effective-cover",
            headers=superuser_token_headers,
            params={"as_of": "2026-06-14"},
        ).json()["is_covered"]
        is False
    )
    on_day = client.get(
        f"{settings.API_V1_STR}/policies/{one_day_pol_id}/effective-cover",
        headers=superuser_token_headers,
        params={"as_of": "2026-06-15"},
    ).json()
    assert on_day["is_covered"] is True
    assert on_day["active_term"]["coverage_start"] == "2026-06-15"
    assert (
        client.get(
            f"{settings.API_V1_STR}/policies/{one_day_pol_id}/effective-cover",
            headers=superuser_token_headers,
            params={"as_of": "2026-06-16"},
        ).json()["is_covered"]
        is False
    )

    # 2. Domestic package with distinct components & Family Medical with dependants (no Risk Note!)
    dom_resp = client.post(
        f"{settings.API_V1_STR}/policies/takeover",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "product_id": str(domestic.id),
            "policy_number": f"POL-DOM-{tag.upper()}",
            "coverage_start": "2026-01-01",
            "coverage_end": "2026-12-31",
            "sum_insured": "8500000.00",
            "total_premium": "32000.00",
            "agreed_cover": {
                "insured_location": "Lavington, Nairobi",
                "components": {
                    "buildings": 6000000,
                    "contents": 2000000,
                    "all_risks": 500000,
                },
            },
        },
    )
    assert dom_resp.status_code == 200
    dom_pol_id = dom_resp.json()["policy_id"]
    dom_term_id = dom_resp.json()["id"]

    med_resp = client.post(
        f"{settings.API_V1_STR}/policies/takeover",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "product_id": str(medical.id),
            "policy_number": f"POL-MED-{tag.upper()}",
            "coverage_start": "2026-01-01",
            "coverage_end": "2026-12-31",
            "sum_insured": "2000000.00",
            "total_premium": "145000.00",
            "agreed_cover": {
                "principal_name": cl.name,
                "dependants": ["Spouse", "Child 1"],
                "inpatient_limit": 2000000,
                "outpatient_limit": 200000,
            },
        },
    )
    assert med_resp.status_code == 200
    med_pol_id = med_resp.json()["policy_id"]
    for resource in ("terms", "effective-cover?as_of=2026-05-01"):
        url = f"{settings.API_V1_STR}/policies/{med_pol_id}/{resource}"
        denied = client.get(url, headers=normal_user_token_headers)
        assert denied.status_code == 403
        assert "Child 1" not in denied.text
        allowed = client.get(url, headers=superuser_token_headers)
        assert allowed.status_code == 200 and "Child 1" in allowed.text
    # Medical never produces a Risk Note
    med_rns = client.get(
        f"{settings.API_V1_STR}/policies/{med_pol_id}/risk-notes",
        headers=superuser_token_headers,
    ).json()
    assert med_rns["count"] == 0

    # 3. Cancel domestic term effective 2026-04-01, then reinstate from 2026-05-01 -> gap preserved!
    cancel_resp = client.post(
        f"{settings.API_V1_STR}/policies/{dom_pol_id}/terms/{dom_term_id}/cancel",
        headers=superuser_token_headers,
        json={
            "effective_date": "2026-04-01",
            "scope": "full_policy",
            "reason": "Client requested suspension",
            "authority": "Client written instruction",
        },
    )
    assert cancel_resp.status_code == 200
    # Cancellation never produces a Risk Note
    assert (
        client.get(
            f"{settings.API_V1_STR}/policies/{dom_pol_id}/risk-notes",
            headers=superuser_token_headers,
        ).json()["count"]
        == 0
    )

    # Upload reinstatement evidence
    doc_resp = client.post(
        f"{settings.API_V1_STR}/documents/upload",
        headers=superuser_token_headers,
        files={"file": ("reinstate.pdf", b"%PDF-1.4 ok", "application/pdf")},
        data={
            "entity_type": DocumentEntityType.CLIENT.value,
            "entity_id": str(cl.id),
            "document_type": DocumentType.POLICY_SCHEDULE.value,
        },
    )
    assert doc_resp.status_code == 200
    ev_id = doc_resp.json()["id"]

    rein_resp = client.post(
        f"{settings.API_V1_STR}/policies/{dom_pol_id}/terms/{dom_term_id}/reinstate",
        headers=superuser_token_headers,
        json={
            "reinstatement_date": "2026-05-01",
            "evidence_document_id": ev_id,
        },
    )
    assert rein_resp.status_code == 200

    # Covered on Mar 31, NOT covered on Apr 15 (preserved gap!), covered on May 1
    assert (
        client.get(
            f"{settings.API_V1_STR}/policies/{dom_pol_id}/effective-cover",
            headers=superuser_token_headers,
            params={"as_of": "2026-03-31"},
        ).json()["is_covered"]
        is True
    )
    gap_check = client.get(
        f"{settings.API_V1_STR}/policies/{dom_pol_id}/effective-cover",
        headers=superuser_token_headers,
        params={"as_of": "2026-04-15"},
    ).json()
    assert gap_check["is_covered"] is False
    assert any(a["kind"] == "gap" for a in gap_check["anomalies"])

    assert (
        client.get(
            f"{settings.API_V1_STR}/policies/{dom_pol_id}/effective-cover",
            headers=superuser_token_headers,
            params={"as_of": "2026-05-01"},
        ).json()["is_covered"]
        is True
    )

    # 4. Policy number change preserves history + linked carrier switch
    num_resp = client.post(
        f"{settings.API_V1_STR}/policies/{dom_pol_id}/policy-number",
        headers=superuser_token_headers,
        json={
            "new_policy_number": f"POL-DOM-NEW-{tag.upper()}",
            "reason": "Carrier endorsement",
        },
    )
    assert num_resp.status_code == 200
    assert num_resp.json()["policy_number"] == f"POL-DOM-NEW-{tag.upper()}"
    assert len(num_resp.json()["policy_number_history"]) == 1

    switch_resp = client.post(
        f"{settings.API_V1_STR}/policies/{dom_pol_id}/carrier-switch",
        headers=superuser_token_headers,
        json={
            "new_product_id": str(medical.id),
            "new_policy_number": f"POL-SW-{tag.upper()}",
            "coverage_start": "2027-01-01",
            "coverage_end": "2027-12-31",
            "total_premium": "40000.00",
        },
    )
    assert switch_resp.status_code == 200
    assert switch_resp.json()["predecessor_policy_id"] == dom_pol_id


def test_r4b_repeatable_takeover_backfill_and_t2_policy_register(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Repeated takeover creates zero duplicates; backfill is idempotent and flags ambiguous dates; T2 distinguishes unknown from zero."""
    tag = random_lower_string()[:6]
    cl, _ins1, _ins2, motor, _domestic, _medical = _setup_client_and_products(db, tag)

    # Repeated takeover with same source_reference creates no duplicate
    payload = {
        "client_id": str(cl.id),
        "product_id": str(motor.id),
        "policy_number": f"POL-TK-{tag.upper()}",
        "source_reference": f"TAKEOVER-{tag}",
        "coverage_start": "2026-02-01",
        "coverage_end": "2027-01-31",
        "sum_insured": "2500000.00",
        "total_premium": "85000.00",
    }
    r1 = client.post(
        f"{settings.API_V1_STR}/policies/takeover",
        headers=superuser_token_headers,
        json=payload,
    )
    r2 = client.post(
        f"{settings.API_V1_STR}/policies/takeover",
        headers=superuser_token_headers,
        json=payload,
    )
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]
    assert r1.json()["policy_id"] == r2.json()["policy_id"]

    # Create a legacy policy with an ISSUED RiskNote and another legacy policy with NO dates (ambiguous)
    leg_evidenced = Policy(
        policy_number=f"LEG-OK-{tag.upper()}",
        client_id=cl.id,
        product_id=motor.id,
        inception_date=date(2025, 1, 1),
    )
    leg_ambiguous = Policy(
        policy_number=f"LEG-AMB-{tag.upper()}",
        client_id=cl.id,
        product_id=motor.id,
        inception_date=date(2025, 1, 1),
    )
    db.add(leg_evidenced)
    db.add(leg_ambiguous)
    db.flush()
    db.add(
        RiskNote(
            risk_note_number=f"RN-LEG-{tag.upper()}",
            policy_id=leg_evidenced.id,
            transaction_type=TransactionType.NEW_BUSINESS,
            status=RiskNoteStatus.ISSUED,
            effective_date=date(2025, 1, 1),
            coverage_start=date(2025, 1, 1),
            coverage_end=date(2025, 12, 31),
            net_premium=Decimal("50000.00"),
            total_amount=Decimal("50265.00"),
        )
    )
    db.commit()

    # Backfill run 1
    bf1 = client.post(
        f"{settings.API_V1_STR}/policies/backfill-terms",
        headers=superuser_token_headers,
    )
    assert bf1.status_code == 200
    bf1_data = bf1.json()
    assert bf1_data["terms_created"] >= 1
    assert str(leg_ambiguous.id) in bf1_data["ambiguous_policy_ids"]

    # Ambiguous policy MUST NOT get an invented annual term!
    amb_terms = client.get(
        f"{settings.API_V1_STR}/policies/{leg_ambiguous.id}/terms",
        headers=superuser_token_headers,
    ).json()
    assert amb_terms["count"] == 0

    # Backfill run 2 is idempotent (0 new terms created)
    bf2 = client.post(
        f"{settings.API_V1_STR}/policies/backfill-terms",
        headers=superuser_token_headers,
    )
    assert bf2.status_code == 200
    assert bf2.json()["terms_created"] == 0

    # T2 Policy Register: JSON & CSV, distinguishing unknown payment from zero
    t2 = client.get(
        f"{settings.API_V1_STR}/reports/t2-policy-register",
        headers=superuser_token_headers,
        params={"as_of": "2026-06-01"},
    )
    assert t2.status_code == 200
    tk_row = next(
        row
        for row in t2.json()["rows"]
        if row["policy_number"] == f"POL-TK-{tag.upper()}"
    )
    assert tk_row["status"] == "Active"
    assert tk_row["payment_status"] == "unknown"
    assert tk_row["premium_paid"] is None

    t2_csv = client.get(
        f"{settings.API_V1_STR}/reports/t2-policy-register.csv",
        headers=superuser_token_headers,
        params={"as_of": "2026-06-01"},
    )
    assert t2_csv.status_code == 200
    assert f"POL-TK-{tag.upper()}" in t2_csv.text
    assert "UNKNOWN" in t2_csv.text
