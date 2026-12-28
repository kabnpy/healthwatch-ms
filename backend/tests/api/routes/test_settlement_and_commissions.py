"""Phase 6 release checks (R4c, R7a, R7b): KES 40,000 direct settlement + dated reversal, credit notes, and KES 85,000 / 17-policy commission reconciliation."""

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


def test_r7a_kes_40000_direct_settlement_dated_reversal_and_r4c_credit_note(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Exact R7a KES 40,000 acceptance case: proof leaves 40k open, 15k + 25k insurer receipts -> 0, agency cash 0, replay idempotent, tomorrow reversal -> 25k while today stays 0."""
    tag = random_lower_string()[:6]
    ins1 = Insurer(name=f"Settle Carrier A {tag}")
    ins2 = Insurer(name=f"Settle Carrier B {tag}")
    db.add(ins1)
    db.add(ins2)
    db.flush()

    cl1 = Client(
        name=f"Settle Client 1 {tag}",
        kra_pin=f"A11{tag.upper()}1Z",
        phone="+254701000111",
    )
    cl2 = Client(
        name=f"Settle Client 2 {tag}",
        kra_pin=f"A12{tag.upper()}2Z",
        phone="+254701000222",
    )
    db.add(cl1)
    db.add(cl2)

    # Agent cannot perform finance-only operations!
    agent_email = random_email()
    agent_pw = f"Pass!{tag}88"
    user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=agent_email, password=agent_pw, role=UserRole.AGENT
        ),
    )
    db.commit()
    agent_headers = user_authentication_headers(
        client=client, email=agent_email, password=agent_pw
    )

    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/obligations",
            headers=agent_headers,
            json={
                "client_id": str(cl1.id),
                "insurer_id": str(ins1.id),
                "issue_date": "2026-08-01",
                "due_date": "2026-08-15",
                "amount": "40000.00",
            },
        ).status_code
        == 403
    )

    # Unauthorized debit note rejected
    unauth_dn = client.post(
        f"{settings.API_V1_STR}/settlements/obligations",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl1.id),
            "insurer_id": str(ins1.id),
            "issue_date": "2026-08-01",
            "due_date": "2026-08-15",
            "amount": "40000.00",
            "issue_authorized_debit_note": True,
            "authorized_by_carrier": False,
        },
    )
    assert unauth_dn.status_code == 422

    # Record KES 40,000 obligation due
    obl = client.post(
        f"{settings.API_V1_STR}/settlements/obligations",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl1.id),
            "insurer_id": str(ins1.id),
            "issue_date": "2026-08-01",
            "due_date": "2026-08-15",
            "amount": "40000.00",
        },
    ).json()
    obl_id = obl["id"]

    # Uploading a screenshot proof_of_payment leaves KES 40,000 outstanding
    client.post(
        f"{settings.API_V1_STR}/documents/upload",
        headers=superuser_token_headers,
        files={"file": ("mpesa.png", b"png-bytes", "image/png")},
        data={
            "entity_type": DocumentEntityType.CLIENT.value,
            "entity_id": str(cl1.id),
            "document_type": DocumentType.PROOF_OF_PAYMENT.value,
        },
    )
    t3_0 = client.get(
        f"{settings.API_V1_STR}/reports/t3-premium-ageing",
        headers=superuser_token_headers,
        params={"as_of": "2026-08-10", "client_id": str(cl1.id)},
    ).json()
    assert t3_0["total_outstanding"] == "40000.00"

    # Verify insurer receipt 1: KES 15,000 -> outstanding 25,000
    r1 = client.post(
        f"{settings.API_V1_STR}/settlements/direct-receipts",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl1.id),
            "insurer_id": str(ins1.id),
            "reference": f"INS-RCP1-{tag}",
            "payment_date": "2026-08-10",
            "amount": "15000.00",
        },
    ).json()
    assert r1["agency_cash_impact"] == "0.00"
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/direct-allocations",
            headers=superuser_token_headers,
            json={
                "receipt_id": r1["id"],
                "obligation_id": obl_id,
                "amount": "15000.00",
                "allocation_date": "2026-08-10",
            },
        ).status_code
        == 200
    )

    t3_1 = client.get(
        f"{settings.API_V1_STR}/reports/t3-premium-ageing",
        headers=superuser_token_headers,
        params={"as_of": "2026-08-10", "client_id": str(cl1.id)},
    ).json()
    assert t3_1["total_outstanding"] == "25000.00"

    # Verify insurer receipt 2: KES 25,000 -> outstanding 0
    r2_payload = {
        "client_id": str(cl1.id),
        "insurer_id": str(ins1.id),
        "reference": f"INS-RCP2-{tag}",
        "payment_date": "2026-08-10",
        "amount": "25000.00",
    }
    r2 = client.post(
        f"{settings.API_V1_STR}/settlements/direct-receipts",
        headers=superuser_token_headers,
        json=r2_payload,
    ).json()
    a2_payload = {
        "receipt_id": r2["id"],
        "obligation_id": obl_id,
        "amount": "25000.00",
        "allocation_date": "2026-08-10",
    }
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/direct-allocations",
            headers=superuser_token_headers,
            json=a2_payload,
        ).status_code
        == 200
    )

    # Replay second receipt and allocation -> totals unchanged!
    r2_replay = client.post(
        f"{settings.API_V1_STR}/settlements/direct-receipts",
        headers=superuser_token_headers,
        json=r2_payload,
    ).json()
    assert r2_replay["id"] == r2["id"]
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/direct-allocations",
            headers=superuser_token_headers,
            json=a2_payload,
        ).status_code
        == 200
    )

    # Agency cash stays strictly zero!
    t4_today = client.get(
        f"{settings.API_V1_STR}/reports/t4-payment-register",
        headers=superuser_token_headers,
        params={"as_of": "2026-08-10", "client_id": str(cl1.id)},
    ).json()
    assert t4_today["agency_cash_total"] == "0.00"
    assert t4_today["total_allocated"] == "40000.00"

    earlier = client.post(
        f"{settings.API_V1_STR}/settlements/direct-receipts",
        headers=superuser_token_headers,
        json={**r2_payload, "reference": f"EARLY-{tag}", "payment_date": "2026-08-09"},
    ).json()
    conflict = client.post(
        f"{settings.API_V1_STR}/settlements/direct-allocations",
        headers=superuser_token_headers,
        json={
            **a2_payload,
            "receipt_id": earlier["id"],
            "allocation_date": "2026-08-09",
        },
    )
    assert conflict.status_code == 409

    # Reverse second receipt tomorrow (2026-08-11)
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/direct-receipts/{r2['id']}/reverse",
            headers=superuser_token_headers,
            json={"effective_date": "2026-08-11", "reason": "Bounced EFT"},
        ).status_code
        == 200
    )

    # Today's historical cutoff STILL shows 0.00 outstanding!
    t3_today_hist = client.get(
        f"{settings.API_V1_STR}/reports/t3-premium-ageing",
        headers=superuser_token_headers,
        params={"as_of": "2026-08-10", "client_id": str(cl1.id)},
    ).json()
    assert t3_today_hist["total_outstanding"] == "0.00"

    # Tomorrow's cutoff returns to 25,000.00 outstanding!
    t3_tomorrow = client.get(
        f"{settings.API_V1_STR}/reports/t3-premium-ageing",
        headers=superuser_token_headers,
        params={"as_of": "2026-08-11", "client_id": str(cl1.id)},
    ).json()
    assert t3_tomorrow["total_outstanding"] == "25000.00"

    # Reject wrong-client and wrong-insurer allocation
    wrong_rcp = client.post(
        f"{settings.API_V1_STR}/settlements/direct-receipts",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl2.id),
            "insurer_id": str(ins2.id),
            "reference": f"WRONG-{tag}",
            "payment_date": "2026-08-11",
            "amount": "5000.00",
        },
    ).json()
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/direct-allocations",
            headers=superuser_token_headers,
            json={
                "receipt_id": wrong_rcp["id"],
                "obligation_id": obl_id,
                "amount": "5000.00",
                "allocation_date": "2026-08-11",
            },
        ).status_code
        == 422
    )

    # R4c: Credit note dated 2026-08-12 reduces tomorrow+1 balance from 25k to 20k while preserving 2026-08-11 at 25k
    cn = client.post(
        f"{settings.API_V1_STR}/settlements/adjustments",
        headers=superuser_token_headers,
        json={
            "obligation_id": obl_id,
            "adjustment_type": "credit_note",
            "effective_date": "2026-08-12",
            "amount": "5000.00",
            "reason": "Mid-term risk reduction",
        },
    )
    assert cn.status_code == 200
    assert (
        client.get(
            f"{settings.API_V1_STR}/reports/t3-premium-ageing",
            headers=superuser_token_headers,
            params={"as_of": "2026-08-11", "client_id": str(cl1.id)},
        ).json()["total_outstanding"]
        == "25000.00"
    )
    assert (
        client.get(
            f"{settings.API_V1_STR}/reports/t3-premium-ageing",
            headers=superuser_token_headers,
            params={"as_of": "2026-08-12", "client_id": str(cl1.id)},
        ).json()["total_outstanding"]
        == "20000.00"
    )


def test_r7b_kes_85000_17_policies_commission_reconciliation(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Exact R7b acceptance case: 17 policies (16 x 5k + 1 x 6k = 86k earned), 300 WHT + 200 other = 500 deductions, 85k payment allocated 5k each -> 0 unmatched, 500 still owed."""
    tag = random_lower_string()[:6]
    ins = Insurer(name=f"Comm Carrier {tag}")
    other_ins = Insurer(name=f"Other Comm Carrier {tag}")
    db.add(ins)
    db.add(other_ins)
    db.flush()

    prod = Product(
        insurer_id=ins.id,
        name=f"Comm Motor {tag}",
        class_of_insurance="Motor",
        product_details={
            "commission_arrangements": [
                {
                    "effective_from": "2026-01-01",
                    "rate_percent": "10",
                    "calculation_base": "total_premium",
                    "earning_condition": "on_cover",
                },
                {
                    "effective_from": "2026-10-01",
                    "rate_percent": "12",
                    "calculation_base": "net_premium",
                    "earning_condition": "on_settlement",
                },
            ]
        },
    )
    db.add(prod)
    db.flush()

    cl = Client(
        name=f"Comm Fleet Client {tag}",
        kra_pin=f"P09{tag.upper()}9Z",
        phone="+254722999888",
    )
    db.add(cl)
    db.flush()

    entitlement_ids: list[str] = []
    for i in range(17):
        pol = Policy(
            policy_number=f"COMM-{tag.upper()}-{i + 1:02d}",
            client_id=cl.id,
            product_id=prod.id,
        )
        db.add(pol)
        db.flush()
        term = PolicyTerm(
            policy_id=pol.id,
            term_number=1,
            status=PolicyTermStatus.CONFIRMED,
            coverage_start=date(2026, 1, 1),
            coverage_end=date(2026, 12, 31),
            total_premium=Decimal("60000.00" if i == 16 else "50000.00"),
            agreed_cover={},
        )
        db.add(term)
        db.flush()
        db.commit()  # API requests use a separate connection on PostgreSQL.
        is_last = i == 16
        ent_resp = client.post(
            f"{settings.API_V1_STR}/settlements/commissions/entitlements",
            headers=superuser_token_headers,
            json={
                "insurer_id": str(ins.id),
                "policy_id": str(pol.id),
                "policy_term_id": str(term.id),
                "product_id": str(prod.id),
                "calculation_base": "total_premium",
                "earning_condition": "on_cover",
                "rate_percent": "10.0000",
                "expected_amount": "6000.00" if is_last else "5000.00",
                "earned_amount": "6000.00" if is_last else "5000.00",
                "withholding_tax": "300.00" if is_last else "0.00",
                "other_deductions": "200.00" if is_last else "0.00",
                "due_date": "2026-09-15",
                "earned_date": "2026-01-01",
            },
        )
        assert ent_resp.status_code == 200
        entitlement_ids.append(ent_resp.json()["id"])

    # Record ONE KES 85,000 payment from insurer (idempotent on replay)
    rcp_payload = {
        "insurer_id": str(ins.id),
        "reference": f"COMM-EFT-85K-{tag}",
        "receipt_date": "2026-09-10",
        "amount_received": "85000.00",
    }
    rcp = client.post(
        f"{settings.API_V1_STR}/settlements/commissions/receipts",
        headers=superuser_token_headers,
        json=rcp_payload,
    ).json()
    rcp_replay = client.post(
        f"{settings.API_V1_STR}/settlements/commissions/receipts",
        headers=superuser_token_headers,
        json=rcp_payload,
    ).json()
    assert rcp_replay["id"] == rcp["id"]

    # Manually allocate KES 5,000 to each of the 17 entitlements
    for ent_id in entitlement_ids:
        al = client.post(
            f"{settings.API_V1_STR}/settlements/commissions/allocations",
            headers=superuser_token_headers,
            json={
                "receipt_id": rcp["id"],
                "entitlement_id": ent_id,
                "allocated_amount": "5000.00",
                "allocation_date": "2026-09-10",
            },
        )
        assert al.status_code == 200

    # Verify T5 reconciliation exact numbers after due date (2026-09-25)
    t5 = client.get(
        f"{settings.API_V1_STR}/reports/t5-commission-reconciliation",
        headers=superuser_token_headers,
        params={"as_of": "2026-09-25", "insurer_id": str(ins.id)},
    ).json()
    assert t5["total_earned"] == "86000.00"
    assert t5["total_received"] == "85000.00"
    assert t5["total_allocated"] == "85000.00"
    assert t5["total_withholding"] == "300.00"
    assert t5["total_other_deductions"] == "200.00"
    assert t5["total_deductions"] == "500.00"
    assert t5["total_unmatched_cash"] == "0.00"
    assert t5["total_outstanding"] == "500.00"

    last_row = next(r for r in t5["rows"] if r["entitlement_id"] == entitlement_ids[-1])
    assert last_row["outstanding_amount"] == "500.00"
    assert last_row["days_overdue"] == 10

    def report_at(cutoff: str) -> dict:
        return client.get(
            f"{settings.API_V1_STR}/reports/t5-commission-reconciliation",
            headers=superuser_token_headers,
            params={"as_of": cutoff, "insurer_id": str(ins.id)},
        ).json()

    assert report_at("2025-12-31")["rows"] == []
    assert t5["month_received"] == t5["month_allocated"] == "85000.00"
    reversal = client.post(
        f"{settings.API_V1_STR}/settlements/commissions/adjustments",
        headers=superuser_token_headers,
        json={
            "entitlement_id": entitlement_ids[0],
            "adjustment_type": "reversal",
            "effective_date": "2026-10-01",
            "amount": "500.00",
            "reason": "Carrier correction",
        },
    )
    assert reversal.status_code == 200
    assert report_at("2026-09-30")["total_overpaid"] == "0.00"
    october = report_at("2026-10-01")
    assert october["month_received"] == october["month_allocated"] == "0.00"
    assert october["total_overpaid"] == october["total_outstanding"] == "500.00"

    # T3 and T4 remain completely untouched by commission receipts!
    t3 = client.get(
        f"{settings.API_V1_STR}/reports/t3-premium-ageing",
        headers=superuser_token_headers,
        params={"as_of": "2026-09-25", "insurer_id": str(ins.id)},
    ).json()
    t4 = client.get(
        f"{settings.API_V1_STR}/reports/t4-payment-register",
        headers=superuser_token_headers,
        params={"as_of": "2026-09-25", "insurer_id": str(ins.id)},
    ).json()
    assert t3["total_outstanding"] == "0.00"
    assert t4["total_verified"] == "0.00"


def test_postgres_competing_allocations_preserve_capacity(db: Session) -> None:
    """Two different receipts, two connections, one obligation and one winner."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    import pytest
    from sqlmodel import select

    from app.models import DirectSettlementReceipt, PremiumObligation, User
    from app.services.settlement_commission import (
        DirectSettlementAllocationCreate,
        SettlementCommissionService,
        SettlementConflictError,
    )

    engine = db.get_bind()
    if engine.dialect.name != "postgresql":
        pytest.skip("Requires independent PostgreSQL transactions")
    tag = random_lower_string()[:8]
    insurer = Insurer(name=f"Race {tag}")
    party = Client(name=f"Race {tag}", kra_pin=f"P1{tag.upper()}Z", phone="0712345678")
    db.add_all([insurer, party])
    db.flush()
    actor_id = db.exec(select(User.id).where(User.is_superuser)).first()
    day = date(2026, 8, 10)
    debt = PremiumObligation(
        client_id=party.id,
        insurer_id=insurer.id,
        reference_number=tag,
        issue_date=day,
        due_date=day,
        amount=Decimal("40000"),
    )
    payments = [
        DirectSettlementReceipt(
            client_id=party.id,
            insurer_id=insurer.id,
            reference=f"{tag}-{i}",
            payment_date=day,
            amount=debt.amount,
        )
        for i in range(2)
    ]
    db.add_all([debt, *payments])
    requests = [
        DirectSettlementAllocationCreate(
            receipt_id=p.id,
            obligation_id=debt.id,
            amount=debt.amount,
            allocation_date=day,
        )
        for p in payments
    ]
    db.commit()
    barrier = Barrier(2, timeout=10)

    def allocate(req: DirectSettlementAllocationCreate) -> str:
        with Session(engine) as session:
            actor = session.get(User, actor_id)
            assert actor
            barrier.wait()
            try:
                SettlementCommissionService.allocate_direct_receipt(
                    session=session, req=req, actor=actor
                )
            except SettlementConflictError:
                return "conflict"
            return "posted"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(allocate, requests)) == ["conflict", "posted"]


def test_insurer_confirmation_is_scoped_dated_and_replayable(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
) -> None:
    import json

    tag = random_lower_string()[:7]
    insurer = Insurer(name=f"Written commission {tag}")
    party = Client(
        name=f"Client {tag}", kra_pin=f"P01{tag.upper()}Z", phone="0712345678"
    )
    db.add_all([insurer, party])
    db.flush()
    product = Product(
        insurer_id=insurer.id,
        name=f"Domestic {tag}",
        class_of_insurance="Domestic",
        product_details={
            "commission_arrangements": [
                {
                    "effective_from": "2025-01-01",
                    "rate_percent": "10",
                    "calculation_base": "net_premium",
                    "earning_condition": "on_insurer_confirmation",
                }
            ]
        },
    )
    db.add(product)
    db.flush()
    policy = Policy(
        client_id=party.id, product_id=product.id, policy_number=f"CONF-{tag}"
    )
    db.add(policy)
    db.flush()
    term = PolicyTerm(
        policy_id=policy.id,
        coverage_start=date(2025, 1, 1),
        coverage_end=date(2025, 12, 31),
        net_premium=Decimal("10000.05"),
        total_premium=Decimal("11000.00"),
    )
    finance_email = random_email()
    db.add(term)
    db.commit()
    user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=finance_email, password=f"Pass!{tag}88", role=UserRole.FINANCE
        ),
    )
    db.commit()
    headers = user_authentication_headers(
        client=client, email=finance_email, password=f"Pass!{tag}88"
    )
    url = f"{settings.API_V1_STR}/settlements/commissions/entitlements"
    data = {
        "insurer_id": str(insurer.id),
        "policy_id": str(policy.id),
        "policy_term_id": str(term.id),
        "rate_percent": "10",
        "earning_condition": "on_insurer_confirmation",
        "expected_amount": "1000.01",
        "due_date": "2025-03-01",
    }
    assert (
        client.post(
            url,
            headers=headers,
            json={**data, "earned_amount": "1000.01", "earned_date": "2025-02-01"},
        ).status_code
        == 422
    )
    pending = client.post(url, headers=headers, json=data)
    assert pending.status_code == 200
    ent = pending.json()
    assert Decimal(ent["earned_amount"]) == 0
    endpoint = f"{url}/{ent['id']}/confirm"

    def upload(link: str) -> str:
        response = client.post(
            f"{settings.API_V1_STR}/documents/upload",
            headers=headers,
            files={
                "file": (
                    "confirmation.pdf",
                    b"%PDF-1.4 written confirmation",
                    "application/pdf",
                )
            },
            data={
                "entity_type": "Policy",
                "entity_id": str(policy.id),
                "document_type": "other",
                "metadata_json": json.dumps({"commission_entitlement_id": link}),
            },
        )
        assert response.status_code == 200
        return response.json()["id"]

    body = {
        "document_id": upload(ent["id"]),
        "confirmed_on": "2025-02-01",
        "reference": "Letter 23",
    }
    assert (
        client.post(endpoint, headers=normal_user_token_headers, json=body).status_code
        == 403
    )
    assert (
        client.post(
            endpoint, headers=headers, json={**body, "document_id": upload("wrong")}
        ).status_code
        == 422
    )
    first = client.post(endpoint, headers=headers, json=body)
    assert first.status_code == 200
    assert first.json()["confirmed_by_id"] and first.json()["confirmed_at"]
    assert client.post(endpoint, headers=headers, json=body).json() == first.json()
    assert (
        client.post(
            endpoint, headers=headers, json={**body, "reference": "Changed"}
        ).status_code
        == 409
    )
    assert (
        client.delete(
            f"{settings.API_V1_STR}/documents/{body['document_id']}",
            headers=superuser_token_headers,
        ).status_code
        == 409
    )
    for cutoff, expected in (("2025-01-31", "0.00"), ("2025-02-01", "1000.01")):
        report = client.get(
            f"{settings.API_V1_STR}/reports/t5-commission-reconciliation",
            headers=headers,
            params={"insurer_id": str(insurer.id), "as_of": cutoff},
        )
        assert report.json()["total_earned"] == expected
