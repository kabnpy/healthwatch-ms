import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.models import UserRole
from tests.utils.auth import MockAuth, get_mock_user


@pytest.fixture
def mock_auth():
    auth = MockAuth(app)
    yield auth
    auth.reset()


def test_viewer_blocked_from_all_mutations(
    client: TestClient, mock_auth: MockAuth
) -> None:
    mock_auth.mock_user(get_mock_user(role=UserRole.VIEWER))
    dummy_id = uuid.uuid4()

    # Portfolio & underwriting mutations -> 403
    assert (
        client.post(
            f"{settings.API_V1_STR}/clients/",
            json={
                "full_name": "Test",
                "email": "t@t.com",
                "phone": "123",
                "kra_pin": "A123",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{settings.API_V1_STR}/renewals/",
            json={"policy_id": str(dummy_id), "renewal_date": "2027-01-01"},
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"{settings.API_V1_STR}/renewals/{dummy_id}/transition",
            json={"target_status": "Contacted", "expected_version": 1},
        ).status_code
        == 403
    )

    # Activities & document jobs -> 403
    assert (
        client.post(
            f"{settings.API_V1_STR}/activities/",
            json={"activity_type": "Note", "description": "Test"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{settings.API_V1_STR}/document-jobs/{dummy_id}/process",
        ).status_code
        == 403
    )

    # Finance mutations -> 403
    assert (
        client.post(
            f"{settings.API_V1_STR}/financials/invoices/",
            json={
                "client_id": str(dummy_id),
                "policy_id": str(dummy_id),
                "amount": "1000.00",
                "due_date": "2027-01-01",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{settings.API_V1_STR}/payment-records/",
            json={
                "client_id": str(dummy_id),
                "amount": "1000.00",
                "payment_method": "MPESA",
                "reference": "REF1",
            },
        ).status_code
        == 403
    )

    # Admin/Catalog mutations -> 403
    assert (
        client.post(
            f"{settings.API_V1_STR}/insurers/",
            json={"name": "Test Insurer", "code": "TI"},
        ).status_code
        == 403
    )


def test_agent_blocked_from_finance_and_admin_mutations(
    client: TestClient, mock_auth: MockAuth
) -> None:
    mock_auth.mock_user(get_mock_user(role=UserRole.AGENT))
    dummy_id = uuid.uuid4()

    # Finance mutations -> 403
    assert (
        client.post(
            f"{settings.API_V1_STR}/financials/invoices/",
            json={
                "client_id": str(dummy_id),
                "policy_id": str(dummy_id),
                "amount": "1000.00",
                "due_date": "2027-01-01",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{settings.API_V1_STR}/payment-records/",
            json={
                "client_id": str(dummy_id),
                "amount": "1000.00",
                "payment_method": "MPESA",
                "reference": "REF1",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{settings.API_V1_STR}/payment-records/{dummy_id}/reverse",
            json={"reason": "Test"},
        ).status_code
        == 403
    )

    # Admin/Catalog & deletes -> 403
    assert (
        client.post(
            f"{settings.API_V1_STR}/insurers/",
            json={"name": "Test Insurer", "code": "TI"},
        ).status_code
        == 403
    )
    assert client.delete(f"{settings.API_V1_STR}/clients/{dummy_id}").status_code == 403
    assert (
        client.delete(f"{settings.API_V1_STR}/policies/{dummy_id}").status_code == 403
    )


def test_finance_blocked_from_underwriting_and_admin_mutations(
    client: TestClient, mock_auth: MockAuth
) -> None:
    mock_auth.mock_user(get_mock_user(role=UserRole.FINANCE))
    dummy_id = uuid.uuid4()

    # Underwriting/Portfolio mutations -> 403
    assert (
        client.post(
            f"{settings.API_V1_STR}/clients/",
            json={
                "full_name": "Test",
                "email": "t@t.com",
                "phone": "123",
                "kra_pin": "A123",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{settings.API_V1_STR}/renewals/",
            json={"policy_id": str(dummy_id), "renewal_date": "2027-01-01"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"{settings.API_V1_STR}/claims/",
            json={
                "policy_id": str(dummy_id),
                "claim_number": "CLM-1",
                "incident_date": "2026-12-01",
                "description": "Test",
            },
        ).status_code
        == 403
    )

    # Admin/Catalog & deletes -> 403
    assert (
        client.post(
            f"{settings.API_V1_STR}/insurers/",
            json={"name": "Test Insurer", "code": "TI"},
        ).status_code
        == 403
    )
    assert client.delete(f"{settings.API_V1_STR}/clients/{dummy_id}").status_code == 403
