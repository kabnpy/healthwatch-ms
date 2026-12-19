import uuid
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import (
    BusinessEvent,
    Client,
    Insurer,
    PremiumCalculation,
    PricingMethod,
    Product,
    RateBracket,
    RateTableStatus,
    RateTableVersion,
    RiskNote,
)


def _create_insurer_and_product(
    db: Session,
    *,
    is_manual_pricing: bool = False,
    default_commission_rate: Decimal = Decimal("10.00"),
    class_of_insurance: str = "Motor Private",
) -> Product:
    insurer = Insurer(name=f"Insurer-{uuid.uuid4().hex[:6]}", paybill_number="123456")
    db.add(insurer)
    db.flush()

    product = Product(
        insurer_id=insurer.id,
        name=f"Product-{uuid.uuid4().hex[:6]}",
        class_of_insurance=class_of_insurance,
        is_manual_pricing=is_manual_pricing,
        default_commission_rate=default_commission_rate,
    )
    db.add(product)
    db.flush()
    return product


def _create_published_rate_table(
    db: Session,
    *,
    product: Product,
    rate_value: Decimal = Decimal("0.04"),
    min_premium: Decimal = Decimal("37500.00"),
) -> RateTableVersion:
    rtv = RateTableVersion(
        insurer_id=product.insurer_id,
        class_of_insurance=product.class_of_insurance,
        version_number=1,
        status=RateTableStatus.PUBLISHED,
        pricing_method=PricingMethod.BRACKETED_PERCENTAGE,
        effective_from=date(2025, 1, 1),
        source_reference="Test schedule",
    )
    db.add(rtv)
    db.flush()

    bracket = RateBracket(
        rate_table_version_id=rtv.id,
        min_value=Decimal("0.00"),
        max_value=None,
        rate_percent=rate_value,
        minimum_premium=min_premium,
        display_label="All values",
    )
    db.add(bracket)
    db.commit()
    db.refresh(rtv)
    return rtv


def test_policy_quote_uses_published_rate_table_version(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    product = _create_insurer_and_product(db)
    _create_published_rate_table(db, product=product)

    resp = client.post(
        f"{settings.API_V1_STR}/calculations/quote",
        headers=superuser_token_headers,
        json={
            "product_id": str(product.id),
            "inputs": {
                "vehicle": {
                    "registration_number": "KAA 123A",
                    "make": "Toyota",
                    "sum_insured": "1000000",
                }
            },
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert Decimal(data["net_premium"]) == Decimal("40000.00")
    assert Decimal(data["training_levy"]) == Decimal("80.00")
    assert Decimal(data["phcf"]) == Decimal("100.00")
    assert Decimal(data["stamp_duty"]) == Decimal("40.00")
    assert Decimal(data["commission_amount"]) == Decimal("4000.00")
    assert Decimal(data["total_premium"]) == Decimal("40220.00")
    assert "total_amount" not in data
    assert "taxes" not in data

    calculation_detail = data["calculation_detail"]
    assert Decimal(calculation_detail["basic_premium"]) == Decimal("40000.00")
    assert Decimal(calculation_detail["net_premium"]) == Decimal("40000.00")
    assert Decimal(calculation_detail["total_premium"]) == Decimal("40220.00")
    assert calculation_detail["taxes"]["training_levy"] == "80.00"
    assert calculation_detail["taxes"]["phcf"] == "100.00"
    assert calculation_detail["taxes"]["stamp_duty"] == "40.00"

    rule_provenance = data["rule_provenance"]
    assert rule_provenance["pricing_method"] == "bracketed_percentage"
    assert rule_provenance["source_reference"] == "Test schedule"
    assert rule_provenance["rate_table_version_id"] is not None


def test_policy_quote_missing_published_rate_table_returns_400(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    product = _create_insurer_and_product(db)
    db.commit()

    resp = client.post(
        f"{settings.API_V1_STR}/calculations/quote",
        headers=superuser_token_headers,
        json={
            "product_id": str(product.id),
            "inputs": {
                "vehicle": {
                    "registration_number": "KAA 123A",
                    "make": "Toyota",
                    "sum_insured": "1000000",
                }
            },
        },
    )
    assert resp.status_code == 400


def test_policy_issuance_persists_selected_premium_calculation_and_risk_note(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    product = _create_insurer_and_product(db)
    rtv = _create_published_rate_table(db, product=product)

    client_obj = Client(
        name=f"Client-{uuid.uuid4().hex[:6]}",
        kra_pin=f"A{uuid.uuid4().hex[:9].upper()}",
        email=f"client-{uuid.uuid4().hex[:6]}@example.com",
        phone="+254700000001",
    )
    db.add(client_obj)
    db.commit()
    db.refresh(client_obj)

    policy_number = f"POL-{uuid.uuid4().hex[:8].upper()}"
    resp = client.post(
        f"{settings.API_V1_STR}/policies/",
        headers=superuser_token_headers,
        json={
            "policy_number": policy_number,
            "client_id": str(client_obj.id),
            "product_id": str(product.id),
            "coverage_start": "2025-01-01",
            "coverage_end": "2025-12-31",
            "cover_snapshot": {
                "vehicle": {
                    "registration_number": "KAA 123A",
                    "make": "Toyota",
                    "sum_insured": "1000000",
                }
            },
        },
    )
    assert resp.status_code == 200, resp.text
    policy_id = uuid.UUID(resp.json()["id"])

    calc = db.exec(
        select(PremiumCalculation).where(
            PremiumCalculation.policy_id == policy_id,
            PremiumCalculation.is_selected.is_(True),
        )
    ).first()
    assert calc is not None
    assert calc.business_event == BusinessEvent.NEW_BUSINESS
    assert calc.rate_table_version_id == rtv.id
    assert calc.total_premium == Decimal("40220.00")

    rn = db.exec(select(RiskNote).where(RiskNote.policy_id == policy_id)).first()
    assert rn is not None
    assert rn.net_premium == Decimal("40000.00")
    assert rn.commission_amount == Decimal("4000.00")
    assert rn.total_amount == Decimal("40220.00")


def test_endorsement_creation_persists_selected_premium_calculation(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    product = _create_insurer_and_product(db)
    rtv = _create_published_rate_table(db, product=product)

    client_obj = Client(
        name=f"Client-{uuid.uuid4().hex[:6]}",
        kra_pin=f"A{uuid.uuid4().hex[:9].upper()}",
        email=f"client-{uuid.uuid4().hex[:6]}@example.com",
        phone="+254700000001",
    )
    db.add(client_obj)
    db.commit()
    db.refresh(client_obj)

    policy_number = f"POL-{uuid.uuid4().hex[:8].upper()}"
    create_resp = client.post(
        f"{settings.API_V1_STR}/policies/",
        headers=superuser_token_headers,
        json={
            "policy_number": policy_number,
            "client_id": str(client_obj.id),
            "product_id": str(product.id),
            "coverage_start": "2025-01-01",
            "coverage_end": "2025-12-31",
            "cover_snapshot": {
                "vehicle": {
                    "registration_number": "KAA 123A",
                    "make": "Toyota",
                    "sum_insured": "1000000",
                }
            },
        },
    )
    assert create_resp.status_code == 200, create_resp.text
    policy_id = uuid.UUID(create_resp.json()["id"])

    endorse_resp = client.post(
        f"{settings.API_V1_STR}/policies/{policy_id}/endorsements",
        headers=superuser_token_headers,
        json={
            "cover_snapshot": {
                "vehicle": {
                    "registration_number": "KAA 123A",
                    "make": "Toyota",
                    "sum_insured": "1500000",
                }
            },
            "change_description": "Increased sum insured",
            "effective_date": "2025-07-02",
        },
    )
    assert endorse_resp.status_code == 200, endorse_resp.text
    for day, value in (("2025-07-01", "1000000"), ("2025-07-02", "1500000")):
        response = client.get(
            f"{settings.API_V1_STR}/policies/{policy_id}/effective-cover",
            headers=superuser_token_headers,
            params={"as_of": day},
        )
        assert response.status_code == 200
        cover = response.json()["active_term"]["agreed_cover"]
        assert Decimal(str(cover["vehicle"]["sum_insured"])) == Decimal(value)
    invalid = client.post(
        f"{settings.API_V1_STR}/policies/{policy_id}/endorsements",
        headers=superuser_token_headers,
        json={
            "cover_snapshot": cover,
            "change_description": "Outside term",
            "effective_date": "2026-01-01",
        },
    )
    assert invalid.status_code in (400, 422)

    endorsement_calc = db.exec(
        select(PremiumCalculation).where(
            PremiumCalculation.policy_id == policy_id,
            PremiumCalculation.business_event == BusinessEvent.COVER_CHANGE,
            PremiumCalculation.is_selected.is_(True),
        )
    ).first()
    assert endorsement_calc is not None
    assert endorsement_calc.rate_table_version_id == rtv.id
    assert endorsement_calc.total_premium == Decimal("60310.00")

    # A paid endorsement earns commission independently of the unpaid original premium.
    from decimal import ROUND_HALF_UP

    from app.models import TermEndorsement

    term = response.json()["active_term"]
    change = db.exec(
        select(TermEndorsement).where(TermEndorsement.term_id == uuid.UUID(term["id"]))
    ).one()
    base_url = f"{settings.API_V1_STR}/settlements"

    def post(path: str, payload: dict, expected_status: int = 200) -> dict:
        result = client.post(
            f"{base_url}/{path}", headers=superuser_token_headers, json=payload
        )
        assert result.status_code == expected_status, result.text
        return result.json()

    party = {"client_id": str(client_obj.id), "insurer_id": str(product.insurer_id)}
    contract = {"policy_id": str(policy_id), "policy_term_id": term["id"]}
    day = change.effective_date.isoformat()
    amount = str(change.total_delta)
    obligation = {
        **party,
        **contract,
        "transaction_type": "endorsement",
        "issue_date": day,
        "due_date": day,
        "amount": amount,
    }
    post("obligations", obligation, 422)
    link = {"endorsement_id": str(change.risk_note_id)}
    charge = post("obligations", {**obligation, **link})
    receipt = post(
        "direct-receipts",
        {
            **party,
            "reference": str(uuid.uuid4()),
            "payment_date": day,
            "amount": amount,
        },
    )
    post(
        "direct-allocations",
        {
            "receipt_id": receipt["id"],
            "obligation_id": charge["id"],
            "allocation_date": day,
            "amount": amount,
        },
    )
    rate = product.default_commission_rate
    commission = {
        "insurer_id": party["insurer_id"],
        **contract,
        "rate_percent": str(rate),
        "due_date": day,
    }
    url = "commissions/entitlements"

    def earned(net: Decimal) -> str:
        return str((net * rate / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    base = {
        **commission,
        "expected_amount": earned(Decimal(term["net_premium"]) - change.net_delta),
    }
    original = post(url, base)
    payment = {"earned_date": day, "source_settlement_id": receipt["id"]}
    post(url, {**base, **payment, "earned_amount": base["expected_amount"]}, 422)
    delta = earned(change.net_delta)
    payload = {
        **commission,
        **link,
        **payment,
        "expected_amount": delta,
        "earned_amount": delta,
    }
    additional = post(url, payload)
    assert additional["id"] != original["id"]
    assert additional["endorsement_id"] == link["endorsement_id"]
    assert post(url, payload)["id"] == additional["id"]
