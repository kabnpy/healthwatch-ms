"""Phase 1 release checks (R1a & R1b): independent agency installation and controlled staff access."""

from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import (
    AgencyProfile,
    Client,
    DocumentEntityType,
    DocumentJobResourceType,
    DocumentType,
    Insurer,
    Invoice,
    InvoiceStatus,
    Policy,
    Product,
    ProductLine,
    RiskNote,
    RiskNoteStatus,
    SecurityAuditLog,
    TransactionType,
    User,
    UserCreate,
    UserRole,
    get_nairobi_today,
)
from app.services.document_renderer import DocumentRenderer
from app.services.user import user_service
from tests.utils.user import user_authentication_headers
from tests.utils.utils import random_email, random_lower_string


def _create_staff_user(
    db: Session,
    *,
    role: UserRole,
    can_access_kyc: bool = False,
    can_access_medical: bool = False,
    is_active: bool = True,
) -> tuple[User, str]:
    email = random_email()
    password = f"Pass!{random_lower_string()[:8]}"
    user = user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=email,
            password=password,
            full_name=f"Test {role.value}",
            role=role,
            is_active=is_active,
            can_access_kyc=can_access_kyc,
            can_access_medical=can_access_medical,
        ),
    )
    return user, password


def test_r1a_clean_default_has_no_healthwatch_branding(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    """Clean installation exposes neutral defaults with zero HealthWatch branding."""
    for existing in db.exec(select(AgencyProfile)).all():
        db.delete(existing)
    db.commit()

    public_resp = client.get(f"{settings.API_V1_STR}/agency-profile/branding")
    assert public_resp.status_code == 200
    branding = public_resp.json()
    assert "healthwatch" not in branding["agency_name"].lower()
    assert branding["currency"] == "KES"
    assert branding["business_timezone"] == "Africa/Nairobi"

    staff_resp = client.get(
        f"{settings.API_V1_STR}/agency-profile/", headers=superuser_token_headers
    )
    assert staff_resp.status_code == 200
    profile = staff_resp.json()
    assert "healthwatch" not in profile["agency_name"].lower()
    assert profile["default_reminder_days"] == 30
    assert profile["risk_note_prefix"] == "RN"
    assert profile["invoice_prefix"] == "INV"


def test_r1a_branding_and_frozen_snapshot_survive_rename(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Two independent agency identities render without HealthWatch defaults, and earlier snapshots survive rebranding."""
    # Configure Agency A
    resp_a = client.put(
        f"{settings.API_V1_STR}/agency-profile/",
        headers=superuser_token_headers,
        json={
            "agency_name": "Savanna Shield Insurance Agency",
            "legal_name": "Savanna Shield Insurance Agency Ltd",
            "tagline": "Independent Kenyan Intermediary",
            "physical_address": "14 Westlands Road, Nairobi",
            "phone": "+254 700 111 222",
            "email": "desk@savannashield.co.ke",
            "accounts_email": "accounts@savannashield.co.ke",
            "operations_email": "ops@savannashield.co.ke",
            "kra_pin": "P051999888A",
            "ira_registration": "IRA/05/9988/2026",
            "risk_note_prefix": "SAVRN",
            "invoice_prefix": "SAVINV",
            "default_reminder_days": 45,
        },
    )
    assert resp_a.status_code == 200
    assert resp_a.json()["agency_name"] == "Savanna Shield Insurance Agency"
    assert resp_a.json()["risk_note_prefix"] == "SAVRN"

    # Create domain objects to render RiskNote and Invoice snapshots
    insurer = Insurer(name=f"Insurer {random_lower_string()[:6]}")
    db.add(insurer)
    db.flush()
    product = Product(
        insurer_id=insurer.id,
        name=f"Motor Private {random_lower_string()[:6]}",
        class_of_insurance="Motor",
        product_line=ProductLine.MOTOR_COMPREHENSIVE,
    )
    db.add(product)
    db.flush()
    cl = Client(
        name="Amina Ochieng",
        kra_pin=f"A00{random_lower_string()[:8].upper()}",
        phone="+254712345678",
        email="amina@example.co.ke",
    )
    db.add(cl)
    db.flush()
    policy = Policy(
        policy_number=f"POL-{random_lower_string()[:6].upper()}",
        client_id=cl.id,
        product_id=product.id,
    )
    db.add(policy)
    db.flush()
    rn = RiskNote(
        risk_note_number="SAVRN-0001",
        policy_id=policy.id,
        transaction_type=TransactionType.NEW_BUSINESS,
        status=RiskNoteStatus.ISSUED,
        effective_date=date(2026, 1, 1),
        coverage_start=date(2026, 1, 1),
        coverage_end=date(2026, 12, 31),
        net_premium=Decimal("50000.00"),
        total_amount=Decimal("50265.00"),
    )
    inv = Invoice(
        invoice_number="SAVINV-0001",
        client_id=cl.id,
        date_issued=date(2026, 1, 1),
        due_date=date(2026, 1, 15),
        total_amount=Decimal("50265.00"),
        balance_due=Decimal("50265.00"),
        status=InvoiceStatus.UNPAID,
    )
    db.add(rn)
    db.add(inv)
    db.commit()

    # Freeze snapshots under Agency A
    rn_snap_a = DocumentRenderer.build_snapshot(
        session=db, resource_type=DocumentJobResourceType.RISK_NOTE, resource_id=rn.id
    )
    inv_snap_a = DocumentRenderer.build_snapshot(
        session=db, resource_type=DocumentJobResourceType.INVOICE, resource_id=inv.id
    )
    rn_html_a = DocumentRenderer.render_html(
        rn_snap_a, resource_type=DocumentJobResourceType.RISK_NOTE
    ).html
    inv_html_a = DocumentRenderer.render_html(
        inv_snap_a, resource_type=DocumentJobResourceType.INVOICE
    ).html

    assert "Savanna Shield Insurance Agency" in rn_html_a
    assert "P051999888A" in rn_html_a
    assert "healthwatch" not in rn_html_a.lower()
    assert "Savanna Shield Insurance Agency" in inv_html_a
    assert "healthwatch" not in inv_html_a.lower()

    # Rebrand to Agency B
    resp_b = client.put(
        f"{settings.API_V1_STR}/agency-profile/",
        headers=superuser_token_headers,
        json={
            "agency_name": "Rift Valley Risk Advisors",
            "kra_pin": "P052777666B",
        },
    )
    assert resp_b.status_code == 200

    # Newly built snapshot uses Agency B
    rn_snap_b = DocumentRenderer.build_snapshot(
        session=db, resource_type=DocumentJobResourceType.RISK_NOTE, resource_id=rn.id
    )
    rn_html_b = DocumentRenderer.render_html(
        rn_snap_b, resource_type=DocumentJobResourceType.RISK_NOTE
    ).html
    assert "Rift Valley Risk Advisors" in rn_html_b
    assert "P052777666B" in rn_html_b
    assert "Savanna Shield Insurance Agency" not in rn_html_b

    # Earlier frozen snapshot still renders Agency A
    rn_html_a_reprint = DocumentRenderer.render_html(
        rn_snap_a, resource_type=DocumentJobResourceType.RISK_NOTE
    ).html
    assert "Savanna Shield Insurance Agency" in rn_html_a_reprint
    assert "Rift Valley Risk Advisors" not in rn_html_a_reprint

    # Clean up singleton profile so subsequent tests start clean
    for existing in db.exec(select(AgencyProfile)).all():
        db.delete(existing)
    db.commit()


def test_r1b_staff_rbac_deactivation_and_audit_history(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Agents cannot change admin settings; deactivation immediately blocks existing sessions; role changes are audited."""
    agent_user, agent_pw = _create_staff_user(db, role=UserRole.AGENT)
    agent_headers = user_authentication_headers(
        client=client, email=agent_user.email, password=agent_pw
    )

    # Agent cannot modify agency profile or manage users
    r_prof = client.put(
        f"{settings.API_V1_STR}/agency-profile/",
        headers=agent_headers,
        json={"agency_name": "Unauthorized Agency"},
    )
    assert r_prof.status_code == 403

    r_users = client.get(f"{settings.API_V1_STR}/users/", headers=agent_headers)
    assert r_users.status_code == 403

    # Unauthenticated request fails
    assert client.get(f"{settings.API_V1_STR}/agency-profile/").status_code == 401

    # Admin updates agent role & grants KYC permission -> audited
    r_patch = client.patch(
        f"{settings.API_V1_STR}/users/{agent_user.id}",
        headers=superuser_token_headers,
        json={"can_access_kyc": True},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["can_access_kyc"] is True

    # Admin deactivates user -> existing session immediately rejected
    r_deact = client.patch(
        f"{settings.API_V1_STR}/users/{agent_user.id}",
        headers=superuser_token_headers,
        json={"is_active": False},
    )
    assert r_deact.status_code == 200
    assert r_deact.json()["is_active"] is False

    r_after = client.get(f"{settings.API_V1_STR}/users/me", headers=agent_headers)
    assert r_after.status_code in (400, 401, 403)

    # Audit log contains role/permission change and deactivation with actor
    logs_resp = client.get(
        f"{settings.API_V1_STR}/agency-profile/audit-logs",
        headers=superuser_token_headers,
    )
    assert logs_resp.status_code == 200
    events = [entry["event_type"] for entry in logs_resp.json()["data"]]
    assert "role_or_permission_changed" in events
    assert "user_deactivated" in events


def test_r1b_sensitive_kyc_document_access_and_audit(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Users without KYC permission cannot view or download KYC documents; authorized access is audited."""
    cl = Client(
        name="Sensitive Client",
        kra_pin=f"A01{random_lower_string()[:8].upper()}",
        phone="+254700000111",
    )
    db.add(cl)
    db.commit()
    db.refresh(cl)

    # Upload KYC document as admin
    upload_resp = client.post(
        f"{settings.API_V1_STR}/documents/upload",
        headers=superuser_token_headers,
        files={"file": ("kra_pin.pdf", b"%PDF-1.4 kyc test", "application/pdf")},
        data={
            "entity_type": DocumentEntityType.CLIENT.value,
            "entity_id": str(cl.id),
            "document_type": DocumentType.KRA_PIN_CERTIFICATE.value,
        },
    )
    assert upload_resp.status_code == 200
    doc_id = upload_resp.json()["id"]

    # Agent without KYC permission cannot list, read, or download
    agent_no_kyc, pw1 = _create_staff_user(
        db, role=UserRole.AGENT, can_access_kyc=False
    )
    headers_no_kyc = user_authentication_headers(
        client=client, email=agent_no_kyc.email, password=pw1
    )
    list_resp = client.get(
        f"{settings.API_V1_STR}/documents/",
        headers=headers_no_kyc,
        params={"entity_id": str(cl.id)},
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["count"] == 0

    assert (
        client.get(
            f"{settings.API_V1_STR}/documents/{doc_id}", headers=headers_no_kyc
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"{settings.API_V1_STR}/documents/{doc_id}/download",
            headers=headers_no_kyc,
        ).status_code
        == 403
    )

    # Agent with KYC permission can download and triggers audit log
    agent_kyc, pw2 = _create_staff_user(db, role=UserRole.AGENT, can_access_kyc=True)
    headers_kyc = user_authentication_headers(
        client=client, email=agent_kyc.email, password=pw2
    )
    dl_resp = client.get(
        f"{settings.API_V1_STR}/documents/{doc_id}/download",
        headers=headers_kyc,
    )
    assert dl_resp.status_code == 200

    audit_rows = list(
        db.exec(
            select(SecurityAuditLog).where(SecurityAuditLog.target_id == doc_id)
        ).all()
    )
    audit_types = {row.event_type for row in audit_rows}
    assert "sensitive_document_denied" in audit_types
    assert "sensitive_document_accessed" in audit_types


def test_r1_nairobi_business_date_vs_utc_midnight() -> None:
    """21:30 UTC on Dec 18 is already Dec 19 in Africa/Nairobi (UTC+3)."""
    utc_ts = datetime(2026, 12, 18, 21, 30, 0, tzinfo=UTC)
    assert get_nairobi_today(utc_ts) == date(2026, 12, 19)
