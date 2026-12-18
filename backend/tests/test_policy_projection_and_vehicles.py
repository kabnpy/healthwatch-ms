"""Tests for PolicyPublic projection hydration and Vehicle ownership in PolicyService."""

import uuid
from datetime import date
from decimal import Decimal

from sqlmodel import Session

from app.models import (
    Client,
    Insurer,
    Policy,
    PolicyStatus,
    PolicyTerm,
    PolicyTermStatus,
    PremiumCalculation,
    Product,
    RiskNote,
    RiskNoteStatus,
    TransactionType,
)
from app.services.dashboard import get_dashboard_summary
from app.services.policy import PolicyService
from app.services.renewal import RenewalService


def _seed_client_and_product(
    db: Session, *, product_class: str
) -> tuple[Client, Product]:
    insurer = Insurer(name=f"ProjIns-{uuid.uuid4().hex[:6]}")
    db.add(insurer)
    db.flush()

    product = Product(
        insurer_id=insurer.id,
        name=f"ProjProd-{product_class}-{uuid.uuid4().hex[:6]}",
        class_of_insurance=product_class,
        default_commission_rate=Decimal("10.00"),
    )
    db.add(product)
    db.flush()

    client = Client(
        name=f"ProjClient-{uuid.uuid4().hex[:6]}",
        kra_pin=f"A{uuid.uuid4().hex[:9].upper()}",
        email=f"proj-{uuid.uuid4().hex[:6]}@example.com",
        phone="0712345678",
    )
    db.add(client)
    db.flush()
    return client, product


def test_policy_to_public_hydrates_motor_and_medical_consistently(
    db: Session,
) -> None:
    """PolicyService.to_public hydrates coverage_start, coverage_end, active_calculation, and active_note."""
    today = date.today()
    motor_client, motor_product = _seed_client_and_product(db, product_class="Motor")
    motor_policy = Policy(
        policy_number=f"POL-MOT-{uuid.uuid4().hex[:6]}",
        client_id=motor_client.id,
        product_id=motor_product.id,
        status=PolicyStatus.ACTIVE,
        inception_date=today,
    )
    db.add(motor_policy)
    db.flush()

    motor_calc = PremiumCalculation(
        policy_id=motor_policy.id,
        product_id=motor_product.id,
        net_premium=Decimal("50000.00"),
        training_levy=Decimal("100.00"),
        pcf_levy=Decimal("125.00"),
        stamp_duty=Decimal("40.00"),
        total_premium=Decimal("50265.00"),
        commission_amount=Decimal("5000.00"),
    )
    db.add(motor_calc)
    db.flush()

    motor_rn = RiskNote(
        policy_id=motor_policy.id,
        risk_note_number=f"RN-{uuid.uuid4().hex[:8].upper()}",
        transaction_type=TransactionType.NEW_BUSINESS,
        status=RiskNoteStatus.ISSUED,
        effective_date=today,
        coverage_start=today,
        coverage_end=date(today.year + 1, today.month, today.day),
        net_premium=Decimal("50000.00"),
        total_amount=Decimal("50265.00"),
        calculation_id=motor_calc.id,
        cover_snapshot={"vehicle": {"registration_number": "KDA 123A"}},
    )
    db.add(motor_rn)

    med_client, med_product = _seed_client_and_product(db, product_class="Medical")
    med_policy = Policy(
        policy_number=f"POL-MED-{uuid.uuid4().hex[:6]}",
        client_id=med_client.id,
        product_id=med_product.id,
        status=PolicyStatus.ACTIVE,
        inception_date=today,
    )
    db.add(med_policy)
    db.flush()
    db.add(
        PolicyTerm(
            policy_id=med_policy.id,
            term_number=1,
            status=PolicyTermStatus.CONFIRMED,
            coverage_start=today,
            coverage_end=date(today.year + 1, today.month, today.day),
            agreed_cover={"principal_name": med_client.name},
        )
    )

    med_calc = PremiumCalculation(
        policy_id=med_policy.id,
        product_id=med_product.id,
        net_premium=Decimal("80000.00"),
        training_levy=Decimal("160.00"),
        pcf_levy=Decimal("200.00"),
        stamp_duty=Decimal("40.00"),
        total_premium=Decimal("80400.00"),
        commission_amount=Decimal("8000.00"),
    )
    db.add(med_calc)
    db.commit()
    db.refresh(motor_policy)
    db.refresh(med_policy)

    motor_pub = PolicyService.to_public(motor_policy, session=db)
    assert motor_pub.coverage_start == today
    assert motor_pub.coverage_end == motor_rn.coverage_end
    assert motor_pub.active_note is not None
    assert motor_pub.active_note.id == motor_rn.id
    assert motor_pub.active_calculation is not None
    assert motor_pub.active_calculation.id == motor_calc.id

    med_pub = PolicyService.to_public(med_policy, session=db)
    assert med_pub.coverage_start == today
    assert med_pub.coverage_end is not None
    assert med_pub.active_note is None
    assert med_pub.active_calculation is not None
    assert med_pub.active_calculation.id == med_calc.id

    # Dashboard & Renewal horizon must also return hydrated PolicyPublic
    summary = get_dashboard_summary(db, as_of=today)
    assert summary is not None

    horizon = RenewalService.get_horizon(session=db, as_of=today)
    assert horizon is not None


def test_vehicle_crud_validates_policy_and_motor_class(db: Session) -> None:
    """PolicyService.create_vehicle rejects missing policies and non-Motor policies."""
    import pytest

    from app.models import VehicleCreate
    from app.services.policy import PolicyNotFoundError, PolicyValidationError

    with pytest.raises(PolicyNotFoundError):
        PolicyService.create_vehicle(
            session=db,
            vehicle_in=VehicleCreate(
                policy_id=uuid.uuid4(),
                registration_number="KDA 999Z",
                make="Toyota",
                model="Corolla",
                year_of_manufacture=2020,
                insured_value=Decimal("1500000.00"),
            ),
        )

    med_client, med_product = _seed_client_and_product(db, product_class="Medical")
    med_policy = Policy(
        policy_number=f"POL-MED-VEH-{uuid.uuid4().hex[:6]}",
        client_id=med_client.id,
        product_id=med_product.id,
        status=PolicyStatus.ACTIVE,
        inception_date=date.today(),
    )
    db.add(med_policy)
    db.commit()

    with pytest.raises(PolicyValidationError):
        PolicyService.create_vehicle(
            session=db,
            vehicle_in=VehicleCreate(
                policy_id=med_policy.id,
                registration_number="KDA 999Z",
                make="Toyota",
                model="Corolla",
                year_of_manufacture=2020,
                insured_value=Decimal("1500000.00"),
            ),
        )


def test_motor_policy_issuance_auto_creates_vehicle(db: Session) -> None:
    """Issuing a Motor Policy via PolicyService.create_policy auto-persists its Vehicle."""
    from sqlmodel import select

    from app.models import PolicyCreateExtended, Vehicle

    motor_client, motor_product = _seed_client_and_product(db, product_class="Motor")
    motor_product.is_manual_pricing = True
    db.add(motor_product)
    db.commit()
    today = date.today()
    reg = f"KDB {uuid.uuid4().hex[:3].upper()}X"
    cov_end = date(today.year + 1, today.month, today.day)

    policy = PolicyService.create_policy(
        session=db,
        policy_in=PolicyCreateExtended(
            policy_number=f"POL-MOT-AUTO-{uuid.uuid4().hex[:6]}",
            client_id=motor_client.id,
            product_id=motor_product.id,
            status=PolicyStatus.ACTIVE,
            inception_date=today,
            coverage_start=today,
            coverage_end=cov_end,
            risk_details={
                "registration_number": reg,
                "make": "Subaru",
                "model": "Forester",
                "year": 2021,
                "sum_insured": 2500000,
                "manual_net_premium": "75000.00",
            },
        ),
        risk_details={
            "registration_number": reg,
            "make": "Subaru",
            "model": "Forester",
            "year": 2021,
            "sum_insured": 2500000,
            "manual_net_premium": "75000.00",
        },
        coverage_start=today,
        coverage_end=cov_end,
    )

    vehicles = db.exec(
        select(Vehicle).where(
            Vehicle.policy_id == policy.id, Vehicle.deleted_at.is_(None)
        )
    ).all()
    assert len(vehicles) == 1
    assert vehicles[0].registration_number == reg
    assert vehicles[0].make == "Subaru"
    assert vehicles[0].model == "Forester"
    assert vehicles[0].insured_value == Decimal("2500000.00")
