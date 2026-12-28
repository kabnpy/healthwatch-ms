"""Phase 2 release checks (R2a & R2b): minimal enquiries, relationships, repeatable imports, search, and KYC enforcement."""

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import (
    DocumentEntityType,
    DocumentType,
    Insurer,
    Policy,
    PricingMethod,
    Product,
    ProductLine,
    RateBracket,
    RateTableStatus,
    RateTableVersion,
    UserCreate,
    UserRole,
    Vehicle,
    get_nairobi_today,
)
from app.services.user import user_service
from tests.utils.user import user_authentication_headers
from tests.utils.utils import random_email, random_lower_string


def _make_agent(db: Session, *, can_access_kyc: bool) -> tuple[str, str]:
    email = random_email()
    pw = f"Pass!{random_lower_string()[:8]}"
    user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=email,
            password=pw,
            role=UserRole.AGENT,
            can_access_kyc=can_access_kyc,
        ),
    )
    return email, pw


def test_r2a_minimal_enquiry_relationships_repeatable_import_and_search(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Enquiry without KRA PIN, repeatable import with duplicate detection, relationships, and unified search."""
    # 1. Minimal enquiry intake without KRA PIN
    enq_resp = client.post(
        f"{settings.API_V1_STR}/clients/",
        headers=superuser_token_headers,
        json={
            "name": "Wanjiku Kamau",
            "phone": "+254711223344",
            "status": "enquiry",
            "enquiry_purpose": "Motor comprehensive quote for Subaru Forester",
        },
    )
    assert enq_resp.status_code == 200
    enq = enq_resp.json()
    assert enq["kra_pin"] is None
    assert enq["status"] == "enquiry"
    assert enq["enquiry_purpose"] == "Motor comprehensive quote for Subaru Forester"

    # 2. Import preview: malformed row + company + director + possible duplicate of Wanjiku
    tag = random_lower_string()[:6]
    import_rows = [
        {
            "source_reference": f"CORP-{tag}",
            "client_type": "Corporate",
            "name": f"Acacia Freight Ltd {tag}",
            "kra_pin": f"P05{tag.upper()}1A",
            "phone": "+254720001122",
        },
        {
            "source_reference": f"DIR-{tag}",
            "client_type": "Individual",
            "name": f"David Mwangi {tag}",
            "kra_pin": f"A00{tag.upper()}2B",
            "phone": "+254720001133",
            "related_to_source_reference": f"CORP-{tag}",
            "relationship_role": "director",
        },
        {
            "source_reference": f"BAD-{tag}",
            "name": "",
            "phone": "",
        },
        {
            "source_reference": f"DUP-{tag}",
            "name": "Wanjiku Kamau",
            "phone": "0711223344",
            "resolution": "link_existing",
        },
    ]

    preview = client.post(
        f"{settings.API_V1_STR}/clients/import/preview",
        headers=superuser_token_headers,
        json=import_rows,
    )
    assert preview.status_code == 200
    p_data = preview.json()
    assert p_data["valid_new"] == 2
    assert p_data["malformed"] == 1
    assert p_data["possible_duplicates"] == 1

    # 3. First commit
    commit1 = client.post(
        f"{settings.API_V1_STR}/clients/import/commit",
        headers=superuser_token_headers,
        json=import_rows,
    )
    assert commit1.status_code == 200
    c1 = commit1.json()
    assert c1["created_count"] == 2
    assert c1["matched_existing_count"] == 1
    assert c1["skipped_count"] == 1
    assert c1["relationships_created"] == 1
    company_id = c1["client_ids"][0]

    # 4. Repeat import creates ZERO duplicates
    commit2 = client.post(
        f"{settings.API_V1_STR}/clients/import/commit",
        headers=superuser_token_headers,
        json=import_rows[:2],
    )
    assert commit2.status_code == 200
    c2 = commit2.json()
    assert c2["created_count"] == 0
    assert c2["matched_existing_count"] == 2
    assert c2["relationships_created"] == 0

    # Verify relationship exists on company
    rels_resp = client.get(
        f"{settings.API_V1_STR}/clients/{company_id}/relationships",
        headers=superuser_token_headers,
    )
    assert rels_resp.status_code == 200
    assert rels_resp.json()["count"] == 1
    assert rels_resp.json()["data"][0]["relationship_role"] == "director"

    # 5. Unified search by policy number and vehicle registration
    insurer = Insurer(name=f"Search Insurer {tag}")
    db.add(insurer)
    db.flush()
    product = Product(
        insurer_id=insurer.id,
        name=f"Motor Search {tag}",
        class_of_insurance="Motor",
        product_line=ProductLine.MOTOR_COMPREHENSIVE,
    )
    db.add(product)
    db.flush()
    import uuid

    pol_num = f"POL-SRCH-{tag.upper()}"
    reg_num = f"KDA{tag[:3].upper()}Z"
    policy = Policy(
        policy_number=pol_num,
        client_id=uuid.UUID(company_id),
        product_id=product.id,
    )
    db.add(policy)
    db.flush()
    from decimal import Decimal

    veh = Vehicle(
        policy_id=policy.id,
        registration_number=reg_num,
        make="Toyota",
        model="Hilux",
        year_of_manufacture=2023,
        insured_value=Decimal("2500000.00"),
    )
    db.add(veh)
    db.commit()

    by_pol = client.get(
        f"{settings.API_V1_STR}/clients/search",
        headers=superuser_token_headers,
        params={"q": pol_num},
    )
    assert by_pol.status_code == 200
    assert any(r["id"] == company_id for r in by_pol.json()["data"])

    by_reg = client.get(
        f"{settings.API_V1_STR}/clients/search",
        headers=superuser_token_headers,
        params={"q": reg_num},
    )
    assert by_reg.status_code == 200
    assert any(r["id"] == company_id for r in by_reg.json()["data"])


def test_r2b_kyc_lifecycle_permissions_expiry_and_placement_block(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """KYC transitions, denied access, import cannot verify, expiry, follow-up resolution, and placement gate."""
    tag = random_lower_string()[:6]
    cl_resp = client.post(
        f"{settings.API_V1_STR}/clients/",
        headers=superuser_token_headers,
        json={
            "name": f"KYC Test Client {tag}",
            "kra_pin": f"A09{tag.upper()}9Z",
            "phone": "+254733000999",
        },
    )
    assert cl_resp.status_code == 200
    client_id = cl_resp.json()["id"]

    # Agent without KYC permission is denied
    e_no, p_no = _make_agent(db, can_access_kyc=False)
    h_no = user_authentication_headers(client=client, email=e_no, password=p_no)
    assert (
        client.get(
            f"{settings.API_V1_STR}/clients/{client_id}/kyc", headers=h_no
        ).status_code
        == 403
    )

    # Agent with KYC permission creates a required KYC item -> opens follow-up
    e_yes, p_yes = _make_agent(db, can_access_kyc=True)
    h_yes = user_authentication_headers(client=client, email=e_yes, password=p_yes)

    # Import cannot confer verification
    bad_import = client.post(
        f"{settings.API_V1_STR}/clients/{client_id}/kyc",
        headers=h_yes,
        json={
            "requirement_code": "kra_pin",
            "label": "KRA PIN Certificate",
            "source": "import",
            "status": "verified",
        },
    )
    assert bad_import.status_code == 422

    kyc_create = client.post(
        f"{settings.API_V1_STR}/clients/{client_id}/kyc",
        headers=h_yes,
        json={
            "requirement_code": "kra_pin",
            "label": "KRA PIN Certificate",
            "scope": "party",
            "required_for_action": "placement",
            "status": "missing",
        },
    )
    assert kyc_create.status_code == 200
    item = kyc_create.json()
    item_id = item["id"]
    followup_id = item["followup_activity_id"]
    assert followup_id is not None

    # Placement is blocked while KYC is missing
    insurer = Insurer(name=f"KYC Insurer {tag}")
    db.add(insurer)
    db.flush()
    product = Product(
        insurer_id=insurer.id,
        name=f"KYC Motor {tag}",
        class_of_insurance="Motor",
        product_line=ProductLine.MOTOR_COMPREHENSIVE,
    )
    db.add(product)
    db.flush()
    from decimal import Decimal

    rt = RateTableVersion(
        insurer_id=insurer.id,
        class_of_insurance="Motor",
        version_number=1,
        status=RateTableStatus.PUBLISHED,
        pricing_method=PricingMethod.BRACKETED_PERCENTAGE,
        effective_from=date(2025, 1, 1),
        source_reference=f"TARIFF-{tag}",
    )
    db.add(rt)
    db.flush()
    db.add(
        RateBracket(
            rate_table_version_id=rt.id,
            min_value=Decimal("0.00"),
            max_value=Decimal("10000000.00"),
            rate_percent=Decimal("4.0000"),
            minimum_premium=Decimal("15000.00"),
            display_label="Standard",
        )
    )
    db.commit()

    blocked_place = client.post(
        f"{settings.API_V1_STR}/policies/",
        headers=superuser_token_headers,
        json={
            "policy_number": f"POL-KYC-{tag.upper()}",
            "client_id": client_id,
            "product_id": str(product.id),
            "coverage_start": "2026-01-01",
            "coverage_end": "2026-12-31",
            "cover_snapshot": {
                "vehicle": {
                    "registration_number": f"KDB{tag[:3].upper()}A",
                    "make": "Toyota",
                    "model": "Corolla",
                    "year_of_manufacture": 2022,
                    "sum_insured": 1500000,
                },
                "sum_insured": 1500000,
            },
        },
    )
    assert blocked_place.status_code in (400, 422)
    assert "kyc" in blocked_place.json()["detail"].lower()

    # Reject without reason fails
    rej_no_reason = client.patch(
        f"{settings.API_V1_STR}/clients/{client_id}/kyc/{item_id}",
        headers=h_yes,
        json={"status": "rejected"},
    )
    assert rej_no_reason.status_code == 422

    # Reject with reason succeeds
    rej = client.patch(
        f"{settings.API_V1_STR}/clients/{client_id}/kyc/{item_id}",
        headers=h_yes,
        json={"status": "rejected", "rejection_reason": "Blurry scan"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    # Upload document & verify with expired date -> effective_status is expired & still blocks
    doc_resp = client.post(
        f"{settings.API_V1_STR}/documents/upload",
        headers=superuser_token_headers,
        files={"file": ("pin.pdf", b"%PDF-1.4 kyc", "application/pdf")},
        data={
            "entity_type": DocumentEntityType.CLIENT.value,
            "entity_id": client_id,
            "document_type": DocumentType.KRA_PIN_CERTIFICATE.value,
        },
    )
    assert doc_resp.status_code == 200
    doc_id = doc_resp.json()["id"]

    yesterday = (get_nairobi_today() - timedelta(days=1)).isoformat()
    exp_ver = client.patch(
        f"{settings.API_V1_STR}/clients/{client_id}/kyc/{item_id}",
        headers=h_yes,
        json={"status": "verified", "document_id": doc_id, "expires_at": yesterday},
    )
    assert exp_ver.status_code == 200
    assert exp_ver.json()["effective_status"] == "expired"

    readiness_exp = client.get(
        f"{settings.API_V1_STR}/clients/{client_id}/kyc/readiness",
        headers=h_yes,
    )
    assert readiness_exp.json()["ready"] is False

    # Update expiry to future -> verified, follow-up resolved, placement allowed!
    next_year = (date.today() + timedelta(days=365)).isoformat()
    ok_ver = client.patch(
        f"{settings.API_V1_STR}/clients/{client_id}/kyc/{item_id}",
        headers=h_yes,
        json={"status": "verified", "document_id": doc_id, "expires_at": next_year},
    )
    assert ok_ver.status_code == 200
    assert ok_ver.json()["effective_status"] == "verified"
    assert ok_ver.json()["verified_by_id"] is not None
    assert ok_ver.json()["verified_at"] is not None
    assert ok_ver.json()["followup_activity_id"] is None

    ok_place = client.post(
        f"{settings.API_V1_STR}/policies/",
        headers=superuser_token_headers,
        json={
            "policy_number": f"POL-KYC-{tag.upper()}",
            "client_id": client_id,
            "product_id": str(product.id),
            "coverage_start": "2026-01-01",
            "coverage_end": "2026-12-31",
            "cover_snapshot": {
                "vehicle": {
                    "registration_number": f"KDB{tag[:3].upper()}A",
                    "make": "Toyota",
                    "model": "Corolla",
                    "year_of_manufacture": 2022,
                    "sum_insured": 1500000,
                },
                "sum_insured": 1500000,
            },
        },
    )
    assert ok_place.status_code == 200
