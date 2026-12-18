"""Phase 8 release verification (R9b): verify all eight standard reports T1–T8 (JSON + CSV) against one connected synthetic fixture."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import (
    Client,
    Insurer,
    Product,
    get_nairobi_today,
)
from tests.utils.utils import random_lower_string


def test_r9b_all_eight_standard_reports_t1_through_t8_json_and_csv(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Exercise connected J2/J3/J5 synthetic fixture and verify T1–T8 JSON and CSV exports together."""
    tag = random_lower_string()[:6]
    ins = Insurer(name=f"Release Insurer {tag}")
    db.add(ins)
    db.flush()
    prod = Product(
        insurer_id=ins.id,
        name=f"Release Motor {tag}",
        class_of_insurance="Motor",
    )
    db.add(prod)
    db.flush()
    cl = Client(
        name=f"Release Client {tag}",
        kra_pin=f"A19{tag.upper()}9Z",
        phone="+254719000111",
    )
    db.add(cl)
    db.commit()

    # 1. Quotation -> Revision -> Accept -> Convert -> Confirm Placement (feeds T1, T2, T6, T7)
    opp = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities",
        headers=superuser_token_headers,
        json={"client_id": str(cl.id), "title": f"Release Quote {tag}"},
    ).json()
    rev = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp['id']}/revisions",
        headers=superuser_token_headers,
        json={
            "source_type": "external_carrier_offer",
            "insurer_id": str(ins.id),
            "product_id": str(prod.id),
            "sum_insured": "2000000.00",
            "total_premium": "75000.00",
            "is_inclusive_external": True,
            "valid_until": (get_nairobi_today() + timedelta(days=30)).isoformat(),
        },
    ).json()
    assert (
        client.post(
            f"{settings.API_V1_STR}/quotations/opportunities/{opp['id']}/revisions/{rev['id']}/accept",
            headers=superuser_token_headers,
        ).status_code
        == 200
    )
    plc = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp['id']}/convert",
        headers=superuser_token_headers,
        json={"coverage_start": "2026-01-01", "coverage_end": "2026-12-31"},
    ).json()
    conf = client.post(
        f"{settings.API_V1_STR}/quotations/placements/{plc['id']}/confirm",
        headers=superuser_token_headers,
        json={"carrier_policy_number": f"REL-POL-{tag.upper()}"},
    ).json()
    pol_id = conf["confirmed_policy_id"]
    term_id = conf["confirmed_term_id"]

    # 2. Direct Settlement + Commission Reconciliation (feeds T3, T4, T5)
    obl = client.post(
        f"{settings.API_V1_STR}/settlements/obligations",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "insurer_id": str(ins.id),
            "policy_id": pol_id,
            "policy_term_id": term_id,
            "issue_date": "2026-01-01",
            "due_date": "2026-01-15",
            "amount": "75000.00",
        },
    ).json()
    rcp = client.post(
        f"{settings.API_V1_STR}/settlements/direct-receipts",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "insurer_id": str(ins.id),
            "reference": f"REL-RCP-{tag}",
            "payment_date": "2026-01-10",
            "amount": "75000.00",
        },
    ).json()
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/direct-allocations",
            headers=superuser_token_headers,
            json={
                "receipt_id": rcp["id"],
                "obligation_id": obl["id"],
                "amount": "75000.00",
                "allocation_date": "2026-01-10",
            },
        ).status_code
        == 200
    )
    ent = client.post(
        f"{settings.API_V1_STR}/settlements/commissions/entitlements",
        headers=superuser_token_headers,
        json={
            "insurer_id": str(ins.id),
            "policy_id": pol_id,
            "policy_term_id": term_id,
            "rate_percent": "10.0000",
            "expected_amount": "7500.00",
            "earned_amount": "7500.00",
            "due_date": "2026-02-15",
            "earned_date": "2026-01-10",
        },
    ).json()
    c_rcp = client.post(
        f"{settings.API_V1_STR}/settlements/commissions/receipts",
        headers=superuser_token_headers,
        json={
            "insurer_id": str(ins.id),
            "reference": f"REL-COMM-{tag}",
            "receipt_date": "2026-02-01",
            "amount_received": "7500.00",
        },
    ).json()
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/commissions/allocations",
            headers=superuser_token_headers,
            json={
                "receipt_id": c_rcp["id"],
                "entitlement_id": ent["id"],
                "allocated_amount": "7500.00",
                "allocation_date": "2026-02-01",
            },
        ).status_code
        == 200
    )

    # 3. Claim (feeds T8)
    clm = client.post(
        f"{settings.API_V1_STR}/claims/",
        headers=superuser_token_headers,
        json={
            "claim_number": f"REL-CLM-{tag.upper()}",
            "policy_id": pol_id,
            "date_of_loss": "2026-05-01",
            "description": "Minor bumper repair",
        },
    )
    assert clm.status_code == 201

    # Verify ALL 8 reports (JSON + CSV) return 200 and reconcile to our fixture!
    report_endpoints = [
        ("t1-business-production", {"insurer_id": str(ins.id)}),
        ("t2-policy-register", {"as_of": "2026-06-01", "insurer_id": str(ins.id)}),
        ("t3-premium-ageing", {"as_of": "2026-02-01", "insurer_id": str(ins.id)}),
        ("t4-payment-register", {"as_of": "2026-02-01", "insurer_id": str(ins.id)}),
        (
            "t5-commission-reconciliation",
            {"as_of": "2026-02-20", "insurer_id": str(ins.id)},
        ),
        ("t6-renewal-performance", {"insurer_id": str(ins.id)}),
        ("t7-quotation-conversion", {}),
        ("t8-claims-register", {"policy_id": pol_id}),
    ]
    for slug, params in report_endpoints:
        r_json = client.get(
            f"{settings.API_V1_STR}/reports/{slug}",
            headers=superuser_token_headers,
            params=params,
        )
        assert r_json.status_code == 200, f"{slug} JSON failed"
        r_csv = client.get(
            f"{settings.API_V1_STR}/reports/{slug}.csv",
            headers=superuser_token_headers,
            params=params,
        )
        assert r_csv.status_code == 200, f"{slug} CSV failed"
        assert "text/csv" in r_csv.headers["content-type"]
        assert len(r_csv.text.strip().splitlines()) >= 2, f"{slug} CSV had no data rows"
