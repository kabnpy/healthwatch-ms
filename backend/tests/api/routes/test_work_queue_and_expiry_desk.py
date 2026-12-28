"""Phase 4 release checks (R5a, R5b, T6): expiry desk buckets, non-renewable suppression, shared work queue, and T6 renewal performance."""

from datetime import date, timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.core.config import settings
from app.models import (
    Client,
    Insurer,
    Product,
    ProductLine,
    Renewal,
    UserCreate,
    UserRole,
    WorkQueueCategory,
)
from app.services.user import user_service
from tests.utils.utils import random_email, random_lower_string


def test_r5a_expiry_desk_buckets_non_renewable_and_read_only(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Verify overdue, 0, 30, 31, 60, 61, 90 day buckets, non-renewable visibility, and zero renewal creation on read."""
    tag = random_lower_string()[:6]
    ins = Insurer(name=f"Expiry Insurer {tag}")
    db.add(ins)
    db.flush()
    prod_ren = Product(
        insurer_id=ins.id,
        name=f"Renewable Motor {tag}",
        class_of_insurance="Motor",
        product_line=ProductLine.MOTOR_COMPREHENSIVE,
        default_renewable=True,
    )
    prod_non_ren = Product(
        insurer_id=ins.id,
        name=f"Single Trip Bond {tag}",
        class_of_insurance="Bond",
        product_line=ProductLine.ALL_RISKS,
        default_renewable=False,
    )
    db.add(prod_ren)
    db.add(prod_non_ren)
    db.flush()
    cl = Client(
        name=f"Expiry Client {tag}",
        kra_pin=f"A07{tag.upper()}1A",
        phone="+254711000222",
    )
    db.add(cl)
    db.commit()

    as_of = date(2026, 6, 1)
    offsets = [-5, 0, 30, 31, 60, 61, 90]
    for idx, offset in enumerate(offsets):
        end_dt = as_of + timedelta(days=offset)
        r = client.post(
            f"{settings.API_V1_STR}/policies/takeover",
            headers=superuser_token_headers,
            json={
                "client_id": str(cl.id),
                "product_id": str(prod_ren.id),
                "policy_number": f"EXP-{offset}-{tag.upper()}-{idx}",
                "coverage_start": (end_dt - timedelta(days=364)).isoformat(),
                "coverage_end": end_dt.isoformat(),
            },
        )
        assert r.status_code == 200

    # Non-renewable policy expiring in 10 days
    r_non = client.post(
        f"{settings.API_V1_STR}/policies/takeover",
        headers=superuser_token_headers,
        json={
            "client_id": str(cl.id),
            "product_id": str(prod_non_ren.id),
            "policy_number": f"NONREN-{tag.upper()}",
            "coverage_start": "2026-05-01",
            "coverage_end": (as_of + timedelta(days=10)).isoformat(),
        },
    )
    assert r_non.status_code == 200

    renewals_before = len(db.exec(select(Renewal)).all())
    desk = client.get(
        f"{settings.API_V1_STR}/work-queue/expiry-desk",
        headers=superuser_token_headers,
        params={"as_of": as_of.isoformat(), "insurer_id": str(ins.id)},
    )
    assert desk.status_code == 200
    d = desk.json()
    assert len(db.exec(select(Renewal)).all()) == renewals_before  # read-only!

    by_pol = {item["policy_number"]: item for item in d["items"]}
    assert by_pol[f"EXP--5-{tag.upper()}-0"]["bucket"] == "overdue"
    assert by_pol[f"EXP-0-{tag.upper()}-1"]["bucket"] == "0_30"
    assert by_pol[f"EXP-30-{tag.upper()}-2"]["bucket"] == "0_30"
    assert by_pol[f"EXP-31-{tag.upper()}-3"]["bucket"] == "31_60"
    assert by_pol[f"EXP-60-{tag.upper()}-4"]["bucket"] == "31_60"
    assert by_pol[f"EXP-61-{tag.upper()}-5"]["bucket"] == "61_90"
    assert by_pol[f"EXP-90-{tag.upper()}-6"]["bucket"] == "61_90"

    non_ren_entry = by_pol[f"NONREN-{tag.upper()}"]
    assert non_ren_entry["is_renewable"] is False
    assert non_ren_entry["suppress_routine_renewal_task"] is True

    # T6 excludes non-renewable policy from eligible_expiries
    t6 = client.get(
        f"{settings.API_V1_STR}/reports/t6-renewal-performance",
        headers=superuser_token_headers,
        params={"insurer_id": str(ins.id)},
    )
    assert t6.status_code == 200
    assert t6.json()["eligible_expiries"] == len(offsets)


def test_r5b_shared_work_queue_all_categories_filtering_and_reassignment(
    client: TestClient,
    db: Session,
    superuser_token_headers: dict[str, str],
) -> None:
    """Exercise all 9 work queue categories, filtering, reassignment history, and closure without establishing cover."""
    tag = random_lower_string()[:6]
    cl = Client(
        name=f"Queue Client {tag}",
        kra_pin=f"A08{tag.upper()}1B",
        phone="+254711000333",
    )
    db.add(cl)
    db.flush()
    agent2 = user_service.create_user(
        session=db,
        user_create=UserCreate(
            email=random_email(),
            password=f"Pass!{tag}99",
            role=UserRole.AGENT,
        ),
    )
    db.commit()

    created_ids: list[str] = []
    for idx, cat in enumerate(WorkQueueCategory):
        resp = client.post(
            f"{settings.API_V1_STR}/work-queue/",
            headers=superuser_token_headers,
            json={
                "category": cat.value,
                "client_id": str(cl.id),
                "next_action": f"Follow up on {cat.value}",
                "due_date": (date(2026, 7, 1) + timedelta(days=idx)).isoformat(),
            },
        )
        assert resp.status_code == 200
        created_ids.append(resp.json()["id"])

    # Reassign first item to agent2 -> preserves reassignment history
    reassign = client.patch(
        f"{settings.API_V1_STR}/work-queue/{created_ids[0]}",
        headers=superuser_token_headers,
        json={
            "owner_id": str(agent2.id),
            "reassignment_reason": "Handover to motor desk",
            "next_action": "Confirm renewal terms with carrier",
        },
    )
    assert reassign.status_code == 200
    assert reassign.json()["owner_id"] == str(agent2.id)
    assert len(reassign.json()["reassignment_history"]) == 1

    # Filter by owner_id
    filtered = client.get(
        f"{settings.API_V1_STR}/work-queue/",
        headers=superuser_token_headers,
        params={"owner_id": str(agent2.id)},
    )
    assert filtered.status_code == 200
    assert filtered.json()["count"] == 1
    assert filtered.json()["data"][0]["id"] == created_ids[0]

    # Complete item
    done = client.patch(
        f"{settings.API_V1_STR}/work-queue/{created_ids[0]}",
        headers=superuser_token_headers,
        json={"status": "completed"},
    )
    assert done.status_code == 200
    assert done.json()["status"] == "completed"
    assert done.json()["completed_at"] is not None
