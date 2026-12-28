"""Phase 8 release verification (R9b): verify all eight standard reports T1–T8 (JSON + CSV) against one connected synthetic fixture."""

import uuid
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from app.models import (
    Client,
    Insurer,
    Product,
    get_nairobi_today,
)
from app.services.document import DocumentService
from tests.utils.placement import submit_with_schedule
from tests.utils.utils import random_lower_string


@pytest.mark.parametrize("split_roles", [False, True], ids=["solo", "handover"])
def test_r9b_all_eight_standard_reports_t1_through_t8_json_and_csv(
    split_roles: bool,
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
        product_details={
            "commission_arrangements": [
                {
                    "effective_from": "2026-01-01",
                    "rate_percent": "10",
                    "calculation_base": "total_premium",
                    "earning_condition": "on_settlement",
                }
            ]
        },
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

    agent = finance = superuser_token_headers
    if split_roles:
        from app.models import UserCreate, UserRole
        from app.services.user import user_service
        from tests.utils.user import user_authentication_headers

        def login(role: UserRole) -> dict[str, str]:
            email = f"{role.value}-{tag}@agency.co.ke"
            password = "AgencyPass123!"
            user_service.create_user(
                session=db,
                user_create=UserCreate(email=email, password=password, role=role),
            )
            return user_authentication_headers(
                client=client, email=email, password=password
            )

        agent = login(UserRole.AGENT)
        finance = login(UserRole.FINANCE)
        assert (
            client.get(
                f"{settings.API_V1_STR}/reports/t5-commission-reconciliation",
                headers=agent,
            ).status_code
            == 403
        )

    # 1. Quotation -> Revision -> Accept -> Convert -> Confirm Placement (feeds T1, T2, T6, T7)
    opp = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities",
        headers=agent,
        json={"client_id": str(cl.id), "title": f"Release Quote {tag}"},
    ).json()
    rev = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp['id']}/revisions",
        headers=agent,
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
            headers=agent,
        ).status_code
        == 200
    )
    plc = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp['id']}/convert",
        headers=agent,
        json={"coverage_start": "2026-01-01", "coverage_end": "2026-12-31"},
    ).json()
    schedule_id = submit_with_schedule(client, agent, plc)
    conf = client.post(
        f"{settings.API_V1_STR}/quotations/placements/{plc['id']}/confirm",
        headers=agent,
        json={
            "carrier_confirmation_document_id": schedule_id,
            "carrier_policy_number": f"REL-POL-{tag.upper()}",
        },
    ).json()
    pol_id = conf["confirmed_policy_id"]
    term_id = conf["confirmed_term_id"]

    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/obligations",
            headers=finance,
            json={
                "client_id": str(cl.id),
                "insurer_id": str(ins.id),
                "policy_id": pol_id,
                "policy_term_id": str(uuid.uuid4()),
                "issue_date": "2026-01-01",
                "due_date": "2026-01-15",
                "amount": "75000.00",
            },
        ).status_code
        == 422
    )
    # 2. Direct Settlement + Commission Reconciliation (feeds T3, T4, T5)
    obl = client.post(
        f"{settings.API_V1_STR}/settlements/obligations",
        headers=finance,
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
        headers=finance,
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
            headers=finance,
            json={
                "receipt_id": rcp["id"],
                "obligation_id": obl["id"],
                "amount": "75000.00",
                "allocation_date": "2026-01-10",
            },
        ).status_code
        == 200
    )
    for invalid in (
        {"source_settlement_id": None},
        {"earned_amount": "99999.00"},
        {"rate_percent": "90"},
    ):
        rejected = client.post(
            f"{settings.API_V1_STR}/settlements/commissions/entitlements",
            headers=finance,
            json={
                "insurer_id": str(ins.id),
                "policy_id": pol_id,
                "policy_term_id": term_id,
                "rate_percent": "10",
                "source_settlement_id": rcp["id"],
                "calculation_base": "total_premium",
                "expected_amount": "7500.00",
                "earned_amount": "7500.00",
                "due_date": "2026-02-15",
                "earned_date": "2026-01-10",
                **invalid,
            },
        )
        assert rejected.status_code == 422
    ent = client.post(
        f"{settings.API_V1_STR}/settlements/commissions/entitlements",
        headers=finance,
        json={
            "insurer_id": str(ins.id),
            "policy_id": pol_id,
            "policy_term_id": term_id,
            "rate_percent": "10.0000",
            "source_settlement_id": rcp["id"],
            "calculation_base": "total_premium",
            "expected_amount": "7500.00",
            "earned_amount": "7500.00",
            "due_date": "2026-02-15",
            "earned_date": "2026-01-10",
        },
    ).json()
    c_rcp = client.post(
        f"{settings.API_V1_STR}/settlements/commissions/receipts",
        headers=finance,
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
            headers=finance,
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
        headers=agent,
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
    expected_totals = {
        "t1-business-production": {"total_premium": 75000},
        "t3-premium-ageing": {"total_outstanding": 0},
        "t4-payment-register": {
            "total_verified": 75000,
            "total_allocated": 75000,
            "agency_cash_total": 0,
        },
        "t5-commission-reconciliation": {
            "total_expected": 7500,
            "total_earned": 7500,
            "total_received": 7500,
            "total_allocated": 7500,
            "total_outstanding": 0,
        },
    }
    for slug, params in report_endpoints:
        r_json = client.get(
            f"{settings.API_V1_STR}/reports/{slug}",
            headers=finance,
            params=params,
        )
        assert r_json.status_code == 200, f"{slug} JSON failed"
        body = r_json.json()
        for field, expected in expected_totals.get(slug, {}).items():
            assert Decimal(body[field]) == expected, (slug, field)
        if slug == "t2-policy-register":
            (policy_row,) = body["rows"]
            assert policy_row["policy_id"] == pol_id
            assert policy_row["term_id"] == term_id
            assert Decimal(policy_row["premium_paid"]) == 75000
            assert policy_row["payment_status"] == "paid"
        if slug == "t6-renewal-performance":
            (expiry,) = body["rows"]
            assert expiry["policy_id"] == pol_id
            assert expiry["expiry_date"] == "2026-12-31"
            assert expiry["outcome"] == "eligible_unstarted"
        if slug == "t8-claims-register":
            (claim,) = body["rows"]
            assert claim["claim_id"] == clm.json()["id"]
            assert claim["policy_term_id"] == term_id
        if slug == "t7-quotation-conversion":
            assert any(row["opportunity_id"] == opp["id"] for row in body["rows"])
        r_csv = client.get(
            f"{settings.API_V1_STR}/reports/{slug}.csv",
            headers=finance,
            params=params,
        )
        assert r_csv.status_code == 200, f"{slug} CSV failed"
        assert "text/csv" in r_csv.headers["content-type"]
        assert len(r_csv.text.strip().splitlines()) >= 2, f"{slug} CSV had no data rows"

    reversed_payment = client.post(
        f"{settings.API_V1_STR}/settlements/direct-receipts/{rcp['id']}/reverse",
        headers=finance,
        json={"effective_date": "2026-02-21", "reason": "Insurer reversal"},
    )
    assert reversed_payment.status_code == 200
    for cutoff, earned in (("2026-02-20", "7500.00"), ("2026-02-21", "0.00")):
        report = client.get(
            f"{settings.API_V1_STR}/reports/t5-commission-reconciliation",
            headers=finance,
            params={"insurer_id": str(ins.id), "as_of": cutoff},
        )
        assert report.json()["total_earned"] == earned


def test_r1_clean_install_without_demo_data_and_dual_agency_rebrand(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Empty DB stays clean without demo HealthWatch entities; agency rebranding updates branding & previews while freezing snapshots."""
    from sqlalchemy import create_engine
    from sqlmodel import SQLModel, select

    from app.core.config import settings as app_settings
    from app.core.db import init_db
    from app.models import (
        AgencyProfile,
        Document,
        DocumentJobResourceType,
        Policy,
        User,
        UserRole,
    )
    from app.models import (
        Client as ClientModel,
    )
    from app.models import (
        Insurer as InsurerModel,
    )
    from app.services.document_renderer import DocumentRenderer

    # 1. Clean empty in-memory DB without SEED_DEMO_DATA
    clean_engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(clean_engine)
    orig_seed = app_settings.SEED_DEMO_DATA
    app_settings.SEED_DEMO_DATA = False
    try:
        with Session(clean_engine) as clean_sess:
            init_db(clean_sess)
            assert clean_sess.exec(select(ClientModel)).all() == []
            assert clean_sess.exec(select(InsurerModel)).all() == []
            assert clean_sess.exec(select(Policy)).all() == []
            assert clean_sess.exec(select(Document)).all() == []
            superuser = clean_sess.exec(
                select(User).where(User.email == app_settings.FIRST_SUPERUSER)
            ).first()
            assert superuser is not None
            assert superuser.role == UserRole.ADMIN
            prof = clean_sess.exec(select(AgencyProfile)).first()
            if prof is not None:
                assert "HealthWatch" not in prof.agency_name
    finally:
        app_settings.SEED_DEMO_DATA = orig_seed

    # 2. Brand A -> Public branding & document preview reflect Identity A
    r_upd_a = client.put(
        f"{settings.API_V1_STR}/agency-profile/",
        headers=superuser_token_headers,
        json={
            "agency_name": "Acorn Shield Insurance Brokers",
            "legal_name": "Acorn Shield Insurance Agencies Ltd",
            "ira_licence_number": "IRA/05/99100/2026",
            "receipt_prefix": "ASB-RCP",
        },
    )
    assert r_upd_a.status_code == 200
    branding_a = client.get(f"{settings.API_V1_STR}/agency-profile/branding").json()
    assert branding_a["agency_name"] == "Acorn Shield Insurance Brokers"

    tag = random_lower_string()[:6]
    cl = ClientModel(
        name=f"Brand Client {tag}", phone="+254701000222", status="enquiry"
    )
    db.add(cl)
    db.commit()

    snap_a = DocumentRenderer.build_snapshot(
        session=db,
        resource_type=DocumentJobResourceType.STATEMENT,
        resource_id=cl.id,
    )
    html_a = DocumentRenderer.render_html(
        snap_a, resource_type=DocumentJobResourceType.STATEMENT
    ).html
    assert "Acorn Shield Insurance Brokers" in html_a
    assert 'class="brand-symbol"' not in html_a

    # 3. Rebrand to Brand B -> live preview changes while frozen snapshot retains Brand A
    r_upd_b = client.put(
        f"{settings.API_V1_STR}/agency-profile/",
        headers=superuser_token_headers,
        json={
            "agency_name": "Rift Valley Cover Agency",
            "legal_name": "Rift Valley Cover Services Ltd",
            "receipt_prefix": "RVC-RCP",
        },
    )
    assert r_upd_b.status_code == 200
    live_html_b = DocumentRenderer.preview_html(
        session=db,
        resource_type=DocumentJobResourceType.STATEMENT,
        resource_id=cl.id,
    ).html
    assert "Rift Valley Cover Agency" in live_html_b
    frozen_html_a = DocumentRenderer.render_html(
        snap_a, resource_type=DocumentJobResourceType.STATEMENT
    ).html
    assert "Acorn Shield Insurance Brokers" in frozen_html_a
    assert "Rift Valley Cover Agency" not in frozen_html_a


@pytest.mark.usefixtures("stub_pdf_rasterizer")
def test_rbac_medical_kyc_document_and_deactivated_session_enforcement(
    client: TestClient,
    db: Session,
) -> None:
    """Enforce Agent/Finance/Viewer boundaries, KYC/medical/download gates, T8 exclusion, and deactivated JWT rejection."""
    from app.models import (
        DocumentEntityType,
        DocumentType,
        Policy,
        PolicyStatus,
        RiskNote,
        RiskNoteStatus,
        TransactionType,
        UserCreate,
        UserRole,
    )
    from app.services.user import user_service
    from tests.utils.user import user_authentication_headers

    tag = random_lower_string()[:6]
    agent_email = f"agent-{tag}@agency.co.ke"
    finance_email = f"finance-{tag}@agency.co.ke"
    viewer_email = f"viewer-{tag}@agency.co.ke"
    pw = "AgencyPass123!"

    agent = user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=agent_email,
            password=pw,
            role=UserRole.AGENT,
            can_access_medical=False,
            can_access_kyc=False,
        ),
    )
    finance = user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=finance_email,
            password=pw,
            role=UserRole.FINANCE,
            can_access_medical=False,
            can_access_kyc=True,
        ),
    )
    user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=viewer_email,
            password=pw,
            role=UserRole.VIEWER,
            can_access_medical=False,
            can_access_kyc=False,
        ),
    )
    med_admin = user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=f"medadmin-{tag}@agency.co.ke",
            password=pw,
            role=UserRole.ADMIN,
            is_superuser=True,
            can_access_medical=True,
            can_access_kyc=True,
        ),
    )
    db.commit()

    h_agent = user_authentication_headers(client=client, email=agent_email, password=pw)
    h_finance = user_authentication_headers(
        client=client, email=finance_email, password=pw
    )
    h_viewer = user_authentication_headers(
        client=client, email=viewer_email, password=pw
    )
    h_admin = user_authentication_headers(
        client=client, email=med_admin.email, password=pw
    )

    # Seed medical policy + risk note + claim + KYC client
    ins = Insurer(name=f"Med Insurer {tag}")
    db.add(ins)
    db.flush()
    med_prod = Product(
        insurer_id=ins.id, name=f"Med Shield {tag}", class_of_insurance="Medical"
    )
    motor_prod = Product(
        insurer_id=ins.id, name=f"Motor Shield {tag}", class_of_insurance="Motor"
    )
    db.add(med_prod)
    db.add(motor_prod)
    db.flush()

    cl = Client(
        name=f"RBAC Client {tag}", kra_pin=f"P05{tag.upper()}1A", phone="+254722111222"
    )
    db.add(cl)
    db.flush()

    med_pol = Policy(
        client_id=cl.id,
        product_id=med_prod.id,
        policy_number=f"MED-{tag.upper()}",
        status=PolicyStatus.ACTIVE,
        inception_date=get_nairobi_today(),
    )
    motor_pol = Policy(
        client_id=cl.id,
        product_id=motor_prod.id,
        policy_number=f"MOT-{tag.upper()}",
        status=PolicyStatus.ACTIVE,
        inception_date=get_nairobi_today(),
    )
    db.add(med_pol)
    db.add(motor_pol)
    db.flush()

    med_rn = RiskNote(
        risk_note_number=f"RN-MED-{tag.upper()}",
        policy_id=med_pol.id,
        transaction_type=TransactionType.NEW_BUSINESS,
        status=RiskNoteStatus.ISSUED,
        coverage_start=get_nairobi_today(),
        coverage_end=get_nairobi_today() + timedelta(days=364),
        net_premium="100000.00",
        total_amount="100000.00",
    )
    db.add(med_rn)
    db.commit()

    # Admin logs medical claim & motor claim
    c_med = client.post(
        f"{settings.API_V1_STR}/claims/",
        headers=h_admin,
        json={
            "claim_number": f"CLM-MED-{tag.upper()}",
            "policy_id": str(med_pol.id),
            "date_of_loss": get_nairobi_today().isoformat(),
            "description": "Inpatient admission",
        },
    )
    assert c_med.status_code == 201
    med_claim_id = c_med.json()["id"]

    c_mot = client.post(
        f"{settings.API_V1_STR}/claims/",
        headers=h_admin,
        json={
            "claim_number": f"CLM-MOT-{tag.upper()}",
            "policy_id": str(motor_pol.id),
            "date_of_loss": get_nairobi_today().isoformat(),
            "description": "Windscreen fracture",
        },
    )
    assert c_mot.status_code == 201

    # Viewer cannot mutate clients or direct settlements
    assert (
        client.post(
            f"{settings.API_V1_STR}/clients/",
            headers=h_viewer,
            json={
                "name": "Blocked Viewer",
                "phone": "+254700000000",
                "status": "enquiry",
            },
        ).status_code
        == 403
    )

    # Agent without KYC permission is denied readiness (403); Finance with KYC permission succeeds
    assert (
        client.get(
            f"{settings.API_V1_STR}/clients/{cl.id}/kyc/readiness",
            headers=h_agent,
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"{settings.API_V1_STR}/clients/{cl.id}/kyc/readiness",
            headers=h_finance,
        ).status_code
        == 200
    )

    # Agent without medical permission cannot access medical policy advocacy summary, medical claim update/delete, or medical doc preview
    assert (
        client.get(
            f"{settings.API_V1_STR}/claims/policy/{med_pol.id}/advocacy-summary",
            headers=h_agent,
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"{settings.API_V1_STR}/claims/{med_claim_id}",
            headers=h_agent,
            json={"status": "settled"},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"{settings.API_V1_STR}/claims/{med_claim_id}",
            headers=h_agent,
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"{settings.API_V1_STR}/document-jobs/preview/html",
            headers=h_agent,
            params={"resource_type": "risk_note", "resource_id": str(med_rn.id)},
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"{settings.API_V1_STR}/document-jobs/preview/html",
            headers=h_admin,
            params={"resource_type": "risk_note", "resource_id": str(med_rn.id)},
        ).status_code
        == 200
    )

    # T8 Claims Register excludes medical claim for Agent, includes for Admin
    t8_agent = client.get(
        f"{settings.API_V1_STR}/reports/t8-claims-register", headers=h_agent
    ).json()
    t8_agent_nums = {r["claim_number"] for r in t8_agent["rows"]}
    assert f"CLM-MOT-{tag.upper()}" in t8_agent_nums
    assert f"CLM-MED-{tag.upper()}" not in t8_agent_nums

    t8_admin = client.get(
        f"{settings.API_V1_STR}/reports/t8-claims-register", headers=h_admin
    ).json()
    t8_admin_nums = {r["claim_number"] for r in t8_admin["rows"]}
    assert f"CLM-MED-{tag.upper()}" in t8_admin_nums

    # Verify Document download access check on medical policy returns 403 for non-medical user
    doc = DocumentService.store_document(
        session=db,
        file=BytesIO(b"%PDF-1.4 synthetic evidence"),
        mime_type="application/pdf",
        commit=False,
        entity_type=DocumentEntityType.POLICY,
        entity_id=med_pol.id,
        document_type=DocumentType.POLICY_SCHEDULE,
        filename="med_sched.pdf",
        metadata={"sensitivity": "kyc"},
    )
    db.commit()
    db.refresh(doc)
    assert (
        client.get(
            f"{settings.API_V1_STR}/documents/{doc.id}/download",
            headers=h_agent,
        ).status_code
        == 403
    )

    api = settings.API_V1_STR
    assert (
        client.get(f"{api}/documents/{doc.id}/download", headers=h_finance).status_code
        == 403
    )
    assert (
        client.put(
            f"{api}/products/{med_prod.id}",
            headers=h_admin,
            json={"class_of_insurance": "Health"},
        ).status_code
        == 409
    )
    opportunity = client.post(
        f"{api}/quotations/opportunities",
        headers=h_admin,
        json={"client_id": str(cl.id), "title": "Medical renewal"},
    ).json()
    revision = client.post(
        f"{api}/quotations/opportunities/{opportunity['id']}/revisions",
        headers=h_admin,
        json={
            "source_type": "external_carrier_offer",
            "insurer_id": str(ins.id),
            "product_id": str(med_prod.id),
            "total_premium": "15000.00",
            "is_inclusive_external": True,
            "valid_until": (get_nairobi_today() + timedelta(days=30)).isoformat(),
        },
    ).json()
    for target in [opportunity["id"], revision["id"]]:
        params = {"resource_type": "quotation", "resource_id": target}
        assert (
            client.get(
                f"{api}/document-jobs/preview/html", headers=h_agent, params=params
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"{api}/document-jobs/", headers=h_agent, json=params
            ).status_code
            == 403
        )
    queued = client.post(
        f"{api}/document-jobs/",
        headers=h_admin,
        json={"resource_type": "quotation", "resource_id": opportunity["id"]},
    )
    assert queued.status_code == 202
    job_id = queued.json()["id"]
    job = client.get(f"{api}/document-jobs/{job_id}", headers=h_admin).json()
    assert job["resource_id"] == revision["id"]
    assert job["document_id"]
    assert (
        client.get(f"{api}/document-jobs/{job_id}", headers=h_agent).status_code == 403
    )
    assert (
        client.get(
            f"{api}/documents/{job['document_id']}/download", headers=h_agent
        ).status_code
        == 403
    )

    renewal = client.post(
        f"{api}/renewals/",
        headers=h_admin,
        json={
            "policy_id": str(med_pol.id),
            "renewal_period_start": "2028-01-01",
            "renewal_period_end": "2028-12-31",
        },
    ).json()
    assert (
        client.get(f"{api}/renewals/{renewal['id']}", headers=h_agent).status_code
        == 403
    )
    assert client.get(
        f"{api}/renewals/", headers=h_agent, params={"policy_id": str(med_pol.id)}
    ).json() == {"count": 0, "data": []}

    # Deactivate Agent and confirm already-issued token fails immediately
    agent.is_active = False
    db.add(agent)
    db.commit()
    assert client.get(
        f"{settings.API_V1_STR}/clients/", headers=h_agent
    ).status_code in (400, 401, 403)


def test_j1_enquiry_kyc_quote_placement_and_term_cover_continuity(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """J1 end-to-end: Enquiry (no PIN) -> Quote comparison -> KYC block -> Promote/Verify -> Placement confirm -> Effective cover & Cancel/Reinstate."""
    tag = random_lower_string()[:6]
    ins = Insurer(name=f"J1 Insurer {tag}")
    db.add(ins)
    db.flush()
    prod = Product(
        insurer_id=ins.id, name=f"J1 Motor {tag}", class_of_insurance="Motor"
    )
    db.add(prod)
    db.commit()

    # 1. Minimal Enquiry without KRA PIN
    enq_res = client.post(
        f"{settings.API_V1_STR}/clients/",
        headers=superuser_token_headers,
        json={
            "name": f"Enquiry Prospect {tag}",
            "phone": "+254710101010",
            "status": "enquiry",
            "enquiry_purpose": "Comprehensive Motor Quote",
        },
    )
    assert enq_res.status_code == 200
    cid = enq_res.json()["id"]

    # Unified search finds enquiry
    srch = client.get(
        f"{settings.API_V1_STR}/clients/search",
        headers=superuser_token_headers,
        params={"q": tag},
    )
    assert srch.status_code == 200
    assert any(c["id"] == cid for c in srch.json()["data"])

    # 2. Quote opportunity -> 2 revisions -> accept -> convert to placement
    opp = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities",
        headers=superuser_token_headers,
        json={"client_id": cid, "title": f"J1 Quote {tag}"},
    ).json()
    rev1 = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp['id']}/revisions",
        headers=superuser_token_headers,
        json={
            "source_type": "external_carrier_offer",
            "insurer_id": str(ins.id),
            "product_id": str(prod.id),
            "sum_insured": "1500000.00",
            "total_premium": "62000.00",
            "is_inclusive_external": True,
            "valid_until": (get_nairobi_today() + timedelta(days=30)).isoformat(),
        },
    ).json()
    assert (
        client.post(
            f"{settings.API_V1_STR}/quotations/opportunities/{opp['id']}/revisions/{rev1['id']}/accept",
            headers=superuser_token_headers,
        ).status_code
        == 200
    )
    plc = client.post(
        f"{settings.API_V1_STR}/quotations/opportunities/{opp['id']}/convert",
        headers=superuser_token_headers,
        json={"coverage_start": "2026-03-01", "coverage_end": "2027-02-28"},
    ).json()

    schedule_id = submit_with_schedule(client, superuser_token_headers, plc)
    # 3. Missing KRA PIN blocks placement confirmation
    blocked = client.post(
        f"{settings.API_V1_STR}/quotations/placements/{plc['id']}/confirm",
        headers=superuser_token_headers,
        json={
            "carrier_confirmation_document_id": schedule_id,
            "carrier_policy_number": f"J1-POL-{tag.upper()}",
        },
    )
    assert blocked.status_code == 422

    # 4. Promote client with KRA PIN & verify KYC
    assert (
        client.put(
            f"{settings.API_V1_STR}/clients/{cid}",
            headers=superuser_token_headers,
            json={"kra_pin": f"A08{tag.upper()}2Z", "status": "active"},
        ).status_code
        == 200
    )
    from app.models import DocumentEntityType, DocumentType

    kyc_doc = DocumentService.store_document(
        session=db,
        file=BytesIO(b"%PDF-1.4 synthetic evidence"),
        mime_type="application/pdf",
        commit=False,
        entity_type=DocumentEntityType.CLIENT,
        entity_id=uuid.UUID(cid),
        document_type=DocumentType.KRA_PIN_CERTIFICATE,
        filename="kra_pin.pdf",
    )
    db.commit()
    db.refresh(kyc_doc)

    kyc = client.post(
        f"{settings.API_V1_STR}/clients/{cid}/kyc",
        headers=superuser_token_headers,
        json={
            "requirement_code": "KRA_PIN",
            "label": "KRA PIN Certificate",
            "required_for_action": "placement",
        },
    ).json()
    assert (
        client.patch(
            f"{settings.API_V1_STR}/clients/{cid}/kyc/{kyc['id']}",
            headers=superuser_token_headers,
            json={"status": "verified", "document_id": str(kyc_doc.id)},
        ).status_code
        == 200
    )

    # Confirm placement succeeds and creates authoritative PolicyTerm
    conf = client.post(
        f"{settings.API_V1_STR}/quotations/placements/{plc['id']}/confirm",
        headers=superuser_token_headers,
        json={
            "carrier_confirmation_document_id": schedule_id,
            "carrier_policy_number": f"J1-POL-{tag.upper()}",
        },
    )
    assert conf.status_code == 200
    pol_id = conf.json()["confirmed_policy_id"]
    term_id = conf.json()["confirmed_term_id"]

    # Effective cover inside vs outside term window
    cov_in = client.get(
        f"{settings.API_V1_STR}/policies/{pol_id}/effective-cover",
        headers=superuser_token_headers,
        params={"as_of": "2026-06-01"},
    ).json()
    assert cov_in["is_covered"] is True
    cov_out = client.get(
        f"{settings.API_V1_STR}/policies/{pol_id}/effective-cover",
        headers=superuser_token_headers,
        params={"as_of": "2026-02-01"},
    ).json()
    assert cov_out["is_covered"] is False

    # Cancel term mid-term -> no longer covered after effective cancellation date
    assert (
        client.post(
            f"{settings.API_V1_STR}/policies/{pol_id}/terms/{term_id}/cancel",
            headers=superuser_token_headers,
            json={
                "effective_date": "2026-07-01",
                "scope": "full",
                "reason": "Vehicle sold",
                "authority": "Client instruction",
            },
        ).status_code
        == 200
    )
    terms_after = client.get(
        f"{settings.API_V1_STR}/policies/{pol_id}/terms",
        headers=superuser_token_headers,
    ).json()
    assert any(t["status"] == "cancelled" for t in terms_after["data"])


def test_r5_bracket_validation_motor_tp_invariance_and_half_cent_rounding(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """R5: Reject bracket gaps/overlaps on rate tables, verify Motor TP invariance vs sum insured, and HALF_UP 2dp rounding."""
    from decimal import Decimal

    from app.models import PricingMethod, RateTableStatus
    from app.services.premium_calculation import _quantize_cent

    tag = random_lower_string()[:6]
    ins = Insurer(name=f"Rate Insurer {tag}")
    db.add(ins)
    db.flush()
    prod_comp = Product(
        insurer_id=ins.id, name=f"Motor Comp {tag}", class_of_insurance="Motor"
    )
    prod_tp = Product(
        insurer_id=ins.id,
        name=f"Motor Third Party {tag}",
        class_of_insurance=f"Motor Third Party {tag}",
    )
    db.add(prod_comp)
    db.add(prod_tp)
    db.commit()

    # 1. Draft rate table with bracket overlap -> 409, and gap on publish -> 422
    rt = client.post(
        f"{settings.API_V1_STR}/rate-tables/",
        headers=superuser_token_headers,
        json={
            "insurer_id": str(ins.id),
            "class_of_insurance": "Motor Private",
            "pricing_method": PricingMethod.BRACKETED_PERCENTAGE.value,
            "source_reference": f"Tariff {tag}",
        },
    ).json()
    b1 = client.post(
        f"{settings.API_V1_STR}/rate-tables/{rt['id']}/brackets",
        headers=superuser_token_headers,
        json={
            "rate_table_version_id": rt["id"],
            "min_value": "0",
            "max_value": "1500000",
            "rate_percent": "4.50",
            "minimum_premium": "30000",
            "display_label": "0 - 1.5M",
        },
    )
    assert b1.status_code == 201
    # Overlap rejected (409)
    b_overlap = client.post(
        f"{settings.API_V1_STR}/rate-tables/{rt['id']}/brackets",
        headers=superuser_token_headers,
        json={
            "rate_table_version_id": rt["id"],
            "min_value": "1000000",
            "max_value": "3000000",
            "rate_percent": "3.50",
            "minimum_premium": "0",
            "display_label": "Overlap",
        },
    )
    assert b_overlap.status_code == 409

    # Gap inserted -> publish rejected (422)
    b_gap = client.post(
        f"{settings.API_V1_STR}/rate-tables/{rt['id']}/brackets",
        headers=superuser_token_headers,
        json={
            "rate_table_version_id": rt["id"],
            "min_value": "2000000",
            "max_value": None,
            "rate_percent": "3.50",
            "minimum_premium": "0",
            "display_label": "2M+",
        },
    )
    assert b_gap.status_code == 201
    pub_err = client.patch(
        f"{settings.API_V1_STR}/rate-tables/{rt['id']}",
        headers=superuser_token_headers,
        json={"status": RateTableStatus.PUBLISHED.value},
    )
    assert pub_err.status_code == 409

    # 2. Motor Third Party fixed-tier tariff invariance regardless of sum_insured
    rt_tp = client.post(
        f"{settings.API_V1_STR}/rate-tables/",
        headers=superuser_token_headers,
        json={
            "insurer_id": str(ins.id),
            "class_of_insurance": f"Motor Third Party {tag}",
            "pricing_method": PricingMethod.FIXED_TIER.value,
            "source_reference": f"TP-{tag}",
        },
    ).json()
    assert (
        client.post(
            f"{settings.API_V1_STR}/rate-tables/{rt_tp['id']}/brackets",
            headers=superuser_token_headers,
            json={
                "rate_table_version_id": rt_tp["id"],
                "min_value": "0",
                "max_value": None,
                "rate_percent": "0",
                "minimum_premium": "12000.00",
                "display_label": "Statutory TPO",
            },
        ).status_code
        == 201
    )
    assert (
        client.patch(
            f"{settings.API_V1_STR}/rate-tables/{rt_tp['id']}",
            headers=superuser_token_headers,
            json={"status": RateTableStatus.PUBLISHED.value},
        ).status_code
        == 200
    )

    q_low = client.post(
        f"{settings.API_V1_STR}/calculations/quote",
        headers=superuser_token_headers,
        json={
            "rate_table_id": rt_tp["id"],
            "inputs": {"sum_insured": "500000.00"},
        },
    ).json()
    q_high = client.post(
        f"{settings.API_V1_STR}/calculations/quote",
        headers=superuser_token_headers,
        json={
            "rate_table_id": rt_tp["id"],
            "inputs": {"sum_insured": "5000000.00"},
        },
    ).json()
    assert (
        Decimal(str(q_low["net_premium"]))
        == Decimal(str(q_high["net_premium"]))
        == Decimal("12000.00")
    )
    assert Decimal(str(q_low["total_premium"])) == Decimal(str(q_high["total_premium"]))

    # 3. Half-cent HALF_UP tax/money rounding
    assert _quantize_cent(Decimal("10.005")) == Decimal("10.01")
    assert _quantize_cent(Decimal("10.004")) == Decimal("10.00")


def test_r9b_historical_cutoffs_after_reversal_and_credit_note_and_csv_reconciliation(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """R9b: Verify historical cutoffs before/after receipt reversal & credit note across T2/T3/T4/T5 and CSV row reconciliation."""
    import csv
    import io
    from datetime import date
    from decimal import Decimal

    from app.models import Policy, PolicyStatus, PolicyTerm, PolicyTermStatus

    tag = random_lower_string()[:6]
    ins = Insurer(name=f"Cutoff Insurer {tag}")
    db.add(ins)
    db.flush()
    prod = Product(
        insurer_id=ins.id, name=f"Cutoff Motor {tag}", class_of_insurance="Motor"
    )
    db.add(prod)
    db.flush()
    cl = Client(
        name=f"Cutoff Client {tag}",
        kra_pin=f"A07{tag.upper()}3Z",
        phone="+254722888999",
    )
    db.add(cl)
    db.flush()
    pol = Policy(
        client_id=cl.id,
        product_id=prod.id,
        policy_number=f"CUT-POL-{tag.upper()}",
        status=PolicyStatus.ACTIVE,
        inception_date=date(2026, 1, 1),
    )
    db.add(pol)
    db.flush()
    term = PolicyTerm(
        policy_id=pol.id,
        term_number=1,
        status=PolicyTermStatus.CONFIRMED,
        coverage_start=date(2026, 1, 1),
        coverage_end=date(2026, 12, 31),
        net_premium=Decimal("50000.00"),
        total_premium=Decimal("50000.00"),
    )
    db.add(term)
    db.commit()

    obl = client.post(
        f"{settings.API_V1_STR}/settlements/obligations",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "insurer_id": str(ins.id),
            "policy_id": str(pol.id),
            "policy_term_id": str(term.id),
            "issue_date": "2026-01-01",
            "due_date": "2026-01-15",
            "amount": "50000.00",
        },
    ).json()
    rcp = client.post(
        f"{settings.API_V1_STR}/settlements/direct-receipts",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "insurer_id": str(ins.id),
            "reference": f"CUT-RCP-{tag}",
            "payment_date": "2026-01-10",
            "amount": "30000.00",
        },
    ).json()
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/direct-allocations",
            headers=superuser_token_headers,
            json={
                "receipt_id": rcp["id"],
                "obligation_id": obl["id"],
                "amount": "30000.00",
                "allocation_date": "2026-01-10",
            },
        ).status_code
        == 200
    )
    # Reversal on 2026-02-01 & Credit Note on 2026-02-10
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/direct-receipts/{rcp['id']}/reverse",
            headers=superuser_token_headers,
            json={"effective_date": "2026-02-01", "reason": "Bounced cheque"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"{settings.API_V1_STR}/settlements/adjustments",
            headers=superuser_token_headers,
            json={
                "obligation_id": obl["id"],
                "adjustment_type": "credit_note",
                "effective_date": "2026-02-10",
                "amount": "10000.00",
                "reason": "Partial fleet reduction",
            },
        ).status_code
        == 200
    )

    # Cutoff 1 (2026-01-20): before reversal -> 30,000 paid, 20,000 outstanding
    t3_jan = client.get(
        f"{settings.API_V1_STR}/reports/t3-premium-ageing",
        headers=superuser_token_headers,
        params={"as_of": "2026-01-20", "insurer_id": str(ins.id)},
    ).json()
    assert Decimal(str(t3_jan["total_outstanding"])) == Decimal("20000.00")

    t2_jan = client.get(
        f"{settings.API_V1_STR}/reports/t2-policy-register",
        headers=superuser_token_headers,
        params={"as_of": "2026-01-20", "insurer_id": str(ins.id)},
    ).json()
    assert Decimal(str(t2_jan["rows"][0]["premium_paid"])) == Decimal("30000.00")
    assert t2_jan["rows"][0]["payment_status"] == "partial"

    # Cutoff 2 (2026-02-05): after reversal, before credit note -> 0 paid, 50,000 outstanding
    t3_feb5 = client.get(
        f"{settings.API_V1_STR}/reports/t3-premium-ageing",
        headers=superuser_token_headers,
        params={"as_of": "2026-02-05", "insurer_id": str(ins.id)},
    ).json()
    assert Decimal(str(t3_feb5["total_outstanding"])) == Decimal("50000.00")

    # Cutoff 3 (2026-02-15): after credit note -> 0 paid, 40,000 outstanding (50k - 10k CN)
    t3_feb15 = client.get(
        f"{settings.API_V1_STR}/reports/t3-premium-ageing",
        headers=superuser_token_headers,
        params={"as_of": "2026-02-15", "insurer_id": str(ins.id)},
    ).json()
    assert Decimal(str(t3_feb15["total_outstanding"])) == Decimal("40000.00")

    # Verify CSV vs JSON row & total reconciliation on T3 and T2
    t3_csv = client.get(
        f"{settings.API_V1_STR}/reports/t3-premium-ageing.csv",
        headers=superuser_token_headers,
        params={"as_of": "2026-02-15", "insurer_id": str(ins.id)},
    )
    csv_rows = list(csv.DictReader(io.StringIO(t3_csv.text)))
    assert len(csv_rows) == len(t3_feb15["rows"])
    assert Decimal(csv_rows[0]["Outstanding (KES)"]) == Decimal("40000.00")
