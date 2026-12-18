"""Phase 5 release checks (R3a, R3b, R2 placement gate, T1, T7): direct placement, competing quotations, revisions, inclusive external offers, and conversion reports."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import (
    Client,
    DocumentEntityType,
    DocumentType,
    Insurer,
    Product,
    ProductLine,
    get_nairobi_today,
)
from tests.utils.placement import submit_with_schedule
from tests.utils.utils import random_lower_string


def test_r3a_r3b_direct_placement_competing_quotes_revisions_kyc_gate_and_t1_t7(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Test all three entry paths, valuation revision invalidation, expired quote rejection, inclusive external total, KYC block, and T1/T7 reconciliation."""
    tag = random_lower_string()[:6]
    ins1 = Insurer(name=f"Quote Carrier A {tag}")
    ins2 = Insurer(name=f"Quote Carrier B {tag}")
    db.add(ins1)
    db.add(ins2)
    db.flush()

    motor_a = Product(
        insurer_id=ins1.id,
        name=f"Motor Comp A {tag}",
        class_of_insurance="Motor",
        product_line=ProductLine.MOTOR_COMPREHENSIVE,
    )
    domestic_b = Product(
        insurer_id=ins2.id,
        name=f"Domestic Ext B {tag}",
        class_of_insurance="Domestic",
        product_line=ProductLine.DOMESTIC_PACKAGE,
    )
    medical_b = Product(
        insurer_id=ins2.id,
        name=f"Family Medical B {tag}",
        class_of_insurance="Medical",
        product_line=ProductLine.MEDICAL,
    )
    db.add(motor_a)
    db.add(domestic_b)
    db.add(medical_b)
    db.flush()

    cl = Client(
        name=f"Quotation Client {tag}",
        kra_pin=f"A06{tag.upper()}5C",
        phone="+254712340000",
    )
    db.add(cl)
    db.commit()

    # 1. Direct placement (tariff-free domestic with inclusive external premium) -> excluded from T7!
    direct_resp = client.post(
        f"{settings.API_V1_STR}/quotations/placements/direct",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "product_id": str(domestic_b.id),
            "coverage_start": "2026-03-01",
            "coverage_end": "2027-02-28",
            "sum_insured": "5000000.00",
            "total_premium": "28500.00",
            "is_inclusive_external": True,
            "agreed_cover": {"insured_location": "Karen, Nairobi"},
            "client_instruction_note": "Direct email instruction",
        },
    )
    assert direct_resp.status_code == 200
    direct_id = direct_resp.json()["id"]

    # Unconfirmed placement MUST NOT appear in T1
    t1_before = client.get(
        f"{settings.API_V1_STR}/reports/t1-business-production",
        headers=superuser_token_headers,
        params={"insurer_id": str(ins2.id)},
    ).json()
    assert t1_before["transaction_count"] == 0

    schedule_id = submit_with_schedule(
        client, superuser_token_headers, direct_resp.json()
    )
    # Confirm direct placement -> appears in T1 once (replay is idempotent)
    c1 = client.post(
        f"{settings.API_V1_STR}/quotations/placements/{direct_id}/confirm",
        headers=superuser_token_headers,
        json={
            "carrier_confirmation_document_id": schedule_id,
            "carrier_policy_number": f"DIR-POL-{tag.upper()}",
        },
    )
    assert c1.status_code == 200
    c2 = client.post(
        f"{settings.API_V1_STR}/quotations/placements/{direct_id}/confirm",
        headers=superuser_token_headers,
        json={
            "carrier_confirmation_document_id": schedule_id,
            "carrier_policy_number": f"DIR-POL-{tag.upper()}",
        },
    )
    assert c2.status_code == 200
    assert c1.json()["confirmed_policy_id"] == c2.json()["confirmed_policy_id"]

    t1_after_direct = client.get(
        f"{settings.API_V1_STR}/reports/t1-business-production",
        headers=superuser_token_headers,
        params={"insurer_id": str(ins2.id)},
    ).json()
    assert t1_after_direct["transaction_count"] == 1
    assert t1_after_direct["total_premium"] == "28500.00"

    # 2. Competing quotation opportunity with revisions, override guard, unreconciled itemisation block, and expired rejection
    opp_resp = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities",
        headers=superuser_token_headers,
        json={"client_id": str(cl.id), "title": f"Motor Fleet Quote {tag}"},
    )
    assert opp_resp.status_code == 200
    opp_id = opp_resp.json()["id"]

    # Unreconciled itemisation blocked
    bad_item = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/revisions",
        headers=superuser_token_headers,
        json={
            "source_type": "schedule_quote",
            "insurer_id": str(ins1.id),
            "product_id": str(motor_a.id),
            "net_premium": "60000.00",
            "taxes_total": "310.00",
            "total_premium": "65000.00",
            "is_inclusive_external": False,
        },
    )
    assert bad_item.status_code == 422

    # Negotiated override without evidence/reason blocked
    bad_override = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/revisions",
        headers=superuser_token_headers,
        json={
            "source_type": "negotiated_override",
            "insurer_id": str(ins1.id),
            "product_id": str(motor_a.id),
            "total_premium": "58000.00",
            "is_inclusive_external": True,
        },
    )
    assert bad_override.status_code == 422

    # Rev 1: expired external offer
    yesterday = (get_nairobi_today() - timedelta(days=1)).isoformat()
    rev_exp = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/revisions",
        headers=superuser_token_headers,
        json={
            "source_type": "external_carrier_offer",
            "insurer_id": str(ins1.id),
            "product_id": str(motor_a.id),
            "sum_insured": "1500000.00",
            "total_premium": "62000.00",
            "is_inclusive_external": True,
            "valid_until": yesterday,
        },
    ).json()
    assert (
        client.post(
            f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/revisions/{rev_exp['id']}/accept",
            headers=superuser_token_headers,
        ).status_code
        == 422
    )

    # Rev 2: valid offer, then superseded by Rev 3 (valuation change)
    next_month = (get_nairobi_today() + timedelta(days=30)).isoformat()
    rev2 = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/revisions",
        headers=superuser_token_headers,
        json={
            "source_type": "external_carrier_offer",
            "insurer_id": str(ins1.id),
            "product_id": str(motor_a.id),
            "sum_insured": "1500000.00",
            "total_premium": "60000.00",
            "is_inclusive_external": True,
            "valid_until": next_month,
        },
    ).json()
    rev3 = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/revisions",
        headers=superuser_token_headers,
        json={
            "source_type": "external_carrier_offer",
            "insurer_id": str(ins1.id),
            "product_id": str(motor_a.id),
            "sum_insured": "1800000.00",
            "total_premium": "72000.00",
            "is_inclusive_external": True,
            "valid_until": next_month,
            "supersedes_revision_id": rev2["id"],
        },
    ).json()

    # Old superseded rev2 cannot be accepted
    assert (
        client.post(
            f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/revisions/{rev2['id']}/accept",
            headers=superuser_token_headers,
        ).status_code
        == 422
    )

    # Preview branded HTML quotation (no HealthWatch default)
    html_resp = client.get(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/revisions/{rev3['id']}/preview-html",
        headers=superuser_token_headers,
    )
    assert html_resp.status_code == 200
    assert "72,000.00" in html_resp.text
    assert "healthwatch" not in html_resp.text.lower()

    # Accept rev3 and convert to placement without re-entry
    assert (
        client.post(
            f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/revisions/{rev3['id']}/accept",
            headers=superuser_token_headers,
        ).status_code
        == 200
    )
    plc_resp = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp_id}/convert",
        headers=superuser_token_headers,
        json={"coverage_start": "2026-04-01", "coverage_end": "2027-03-31"},
    )
    assert plc_resp.status_code == 200
    plc_id = plc_resp.json()["id"]
    assert plc_resp.json()["total_premium"] == "72000.00"

    schedule_id = submit_with_schedule(client, superuser_token_headers, plc_resp.json())
    # Retest R2 KYC gate on placement confirmation: add missing KYC -> confirmation blocked -> verify -> confirmation succeeds!
    kyc_item = client.post(
        f"{settings.API_V1_STR}/clients/{cl.id}/kyc",
        headers=superuser_token_headers,
        json={
            "requirement_code": "national_id",
            "label": "National ID",
            "required_for_action": "placement",
            "status": "missing",
        },
    ).json()
    assert (
        client.post(
            f"{settings.API_V1_STR}/quotations/placements/{plc_id}/confirm",
            headers=superuser_token_headers,
            json={
                "carrier_confirmation_document_id": schedule_id,
                "carrier_policy_number": f"QT-POL-{tag.upper()}",
            },
        ).status_code
        == 422
    )

    doc_id = client.post(
        f"{settings.API_V1_STR}/documents/upload",
        headers=superuser_token_headers,
        files={"file": ("id.pdf", b"%PDF-1.4 id", "application/pdf")},
        data={
            "entity_type": DocumentEntityType.CLIENT.value,
            "entity_id": str(cl.id),
            "document_type": DocumentType.NATIONAL_ID_PASSPORT.value,
        },
    ).json()["id"]
    client.patch(
        f"{settings.API_V1_STR}/clients/{cl.id}/kyc/{kyc_item['id']}",
        headers=superuser_token_headers,
        json={"status": "verified", "document_id": doc_id},
    )

    conf_ok = client.post(
        f"{settings.API_V1_STR}/quotations/placements/{plc_id}/confirm",
        headers=superuser_token_headers,
        json={
            "carrier_confirmation_document_id": schedule_id,
            "carrier_policy_number": f"QT-POL-{tag.upper()}",
        },
    )
    assert conf_ok.status_code == 200

    # T7 counts the opportunity ONCE (not 3 revisions!) and excludes the direct placement
    t7 = client.get(
        f"{settings.API_V1_STR}/reports/t7-quotation-conversion",
        headers=superuser_token_headers,
    ).json()
    opp_rows = [r for r in t7["rows"] if r["opportunity_id"] == opp_id]
    assert len(opp_rows) == 1
    assert opp_rows[0]["revision_count"] == 3
    assert opp_rows[0]["status"] == "placed"
    assert all(
        r["confirmed_policy_id"] != c1.json()["confirmed_policy_id"] for r in t7["rows"]
    )
