import uuid
from datetime import date, timedelta
from decimal import Decimal

from sqlmodel import Session

from app.models import (
    Claim,
    ClaimCreate,
    Insurer,
    InsurerCreate,
    Invoice,
    InvoiceCreate,
    Policy,
    PolicyCreateExtended,
    PricingMethod,
    Product,
    ProductCreate,
    RateBracket,
    RateTableStatus,
    RateTableVersion,
)
from app.services.catalog import catalog_service
from app.services.claim import ClaimService
from app.services.client_ledger import ClientLedgerService
from app.services.policy import policy_service
from tests.utils.client import create_random_client
from tests.utils.utils import random_email, random_lower_string


def create_random_insurer(db: Session) -> Insurer:
    name = random_lower_string()
    email = random_email()
    insurer_in = InsurerCreate(name=name, email=email)
    return catalog_service.create_insurer(session=db, insurer_in=insurer_in)


def seed_motor_rate_table(
    db: Session,
    insurer_id: uuid.UUID,
    class_of_insurance: str = "Motor Private",
) -> RateTableVersion:
    rt = RateTableVersion(
        insurer_id=insurer_id,
        class_of_insurance=class_of_insurance,
        pricing_method=PricingMethod.BRACKETED_PERCENTAGE,
        version_number=1,
        status=RateTableStatus.PUBLISHED,
        effective_from=date(2020, 1, 1),
        source_reference="test-motor-seed",
    )
    db.add(rt)
    db.flush()
    db.add(
        RateBracket(
            rate_table_version_id=rt.id,
            min_value=Decimal("0.00"),
            max_value=None,
            rate_percent=Decimal("0.0400"),
            minimum_premium=Decimal("30000.00"),
            display_label="Standard Motor Tier",
        )
    )
    db.commit()
    return rt


def create_random_product(
    db: Session,
    insurer_id: uuid.UUID | None = None,
    class_of_insurance: str = "Generic",
    is_manual_pricing: bool = False,
) -> Product:
    if not insurer_id:
        insurer = create_random_insurer(db)
        insurer_id = insurer.id
    name = random_lower_string()
    product_in = ProductCreate(
        insurer_id=insurer_id,
        name=name,
        class_of_insurance=class_of_insurance,
        is_manual_pricing=is_manual_pricing,
    )
    product = catalog_service.create_product(session=db, product_in=product_in)
    if not is_manual_pricing:
        rt = RateTableVersion(
            insurer_id=insurer_id,
            class_of_insurance=class_of_insurance,
            pricing_method=PricingMethod.FIXED_TIER,
            version_number=1,
            status=RateTableStatus.PUBLISHED,
            effective_from=date(2020, 1, 1),
            source_reference="test-seed",
        )
        db.add(rt)
        db.flush()
        db.add(
            RateBracket(
                rate_table_version_id=rt.id,
                min_value=Decimal("0.00"),
                max_value=None,
                rate_percent=Decimal("0.0000"),
                minimum_premium=Decimal("10000.00"),
                display_label="Standard Tier",
            )
        )
        db.commit()
    return product


def create_random_policy(
    db: Session, client_id: uuid.UUID | None = None, product_id: uuid.UUID | None = None
) -> Policy:
    if not client_id:
        client = create_random_client(db)
        client_id = client.id
    if not product_id:
        product = create_random_product(db)
        product_id = product.id

    policy_number = random_lower_string()
    policy_in = PolicyCreateExtended(
        policy_number=policy_number,
        client_id=client_id,
        product_id=product_id,
        coverage_start=date.today(),
        coverage_end=date.today() + timedelta(days=365),
        cover_snapshot={"info": "random details", "manual_net_premium": "10000.00"},
    )
    return policy_service.create_policy(
        session=db,
        policy_in=policy_in,
        cover_snapshot=policy_in.cover_snapshot,
        coverage_start=policy_in.coverage_start,
        coverage_end=policy_in.coverage_end,
    )


def create_random_invoice(db: Session, client_id: uuid.UUID | None = None) -> Invoice:
    if not client_id:
        client = create_random_client(db)
        client_id = client.id
    invoice_number = f"INV-{uuid.uuid4().hex[:8].upper()}"
    invoice_in = InvoiceCreate(
        invoice_number=invoice_number,
        client_id=client_id,
        date_issued=date.today(),
        total_amount=5000.0,
        balance_due=5000.0,
        status="Unpaid",
    )
    return ClientLedgerService.create_invoice(session=db, invoice_in=invoice_in)


def create_random_claim(db: Session, policy_id: uuid.UUID | None = None) -> Claim:
    if not policy_id:
        policy = create_random_policy(db)
        policy_id = policy.id

    claim_number = random_lower_string()
    claim_in = ClaimCreate(
        claim_number=claim_number,
        policy_id=policy_id,
        date_of_loss=date.today(),
        description="Fender bender",
    )
    return ClaimService.create_claim(session=db, claim_in=claim_in)
