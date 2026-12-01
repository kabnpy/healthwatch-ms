import uuid
from decimal import Decimal

from app.models import (
    BenefitCalculationType,
    MedicalTier,
    PricingMethod,
    RateBenefit,
    RateBracket,
    RateTableStatus,
    RateTableVersion,
)
from app.services.premium_calculation import calculate_premium


def _make_rate_table(
    *,
    class_of_insurance: str,
    pricing_method: PricingMethod,
    brackets: list[RateBracket] | None = None,
    benefits: list[RateBenefit] | None = None,
    medical_tiers: list[MedicalTier] | None = None,
) -> RateTableVersion:
    rt = RateTableVersion(
        id=uuid.uuid4(),
        insurer_id=uuid.uuid4(),
        class_of_insurance=class_of_insurance,
        pricing_method=pricing_method,
        currency="KES",
        version_number=1,
        status=RateTableStatus.PUBLISHED,
    )
    rt.brackets = brackets or []
    rt.benefits = benefits or []
    rt.medical_tiers = medical_tiers or []
    return rt


def test_medical_packaged_evaluates_medical_tiers() -> None:
    rt = _make_rate_table(
        class_of_insurance="Medical",
        pricing_method=PricingMethod.PACKAGED,
        medical_tiers=[
            MedicalTier(
                rate_table_version_id=uuid.uuid4(),
                tier_code="1000000:M",
                benefit_limits={"inpatient_limit": "1000000", "family_size": "M"},
                premium=Decimal("42500.00"),
            )
        ],
    )
    result = calculate_premium(
        rate_table=rt,
        inputs={"tier_code": "1000000:M"},
    )
    assert result.net_premium == Decimal("42500.00")
    assert result.exempt_stamp_duty is True


def test_golfers_fixed_tier_evaluates_rate_benefit() -> None:
    rt = _make_rate_table(
        class_of_insurance="Golfers",
        pricing_method=PricingMethod.FIXED_TIER,
        benefits=[
            RateBenefit(
                rate_table_version_id=uuid.uuid4(),
                code="package_fee",
                name="Package Fee",
                calculation_type=BenefitCalculationType.FIXED_AMOUNT,
                rate_value=Decimal("7500.00"),
                is_mandatory=True,
            )
        ],
    )
    result = calculate_premium(rate_table=rt, inputs={})
    assert result.net_premium == Decimal("7500.00")


def test_personal_accident_fixed_tier_evaluates_occupational_benefit() -> None:
    rt = _make_rate_table(
        class_of_insurance="Personal Accident",
        pricing_method=PricingMethod.FIXED_TIER,
        benefits=[
            RateBenefit(
                rate_table_version_id=uuid.uuid4(),
                code="class_i",
                name="Class I",
                calculation_type=BenefitCalculationType.FIXED_AMOUNT,
                rate_value=Decimal("4500.00"),
                is_mandatory=False,
            ),
            RateBenefit(
                rate_table_version_id=uuid.uuid4(),
                code="class_ii",
                name="Class II",
                calculation_type=BenefitCalculationType.FIXED_AMOUNT,
                rate_value=Decimal("6500.00"),
                is_mandatory=False,
            ),
        ],
    )
    result = calculate_premium(rate_table=rt, inputs={"tier_code": "class_ii"})
    assert result.net_premium == Decimal("6500.00")


def test_motor_tpo_fixed_tier_evaluates_bracket() -> None:
    rt = _make_rate_table(
        class_of_insurance="Motor Third Party",
        pricing_method=PricingMethod.FIXED_TIER,
        brackets=[
            RateBracket(
                rate_table_version_id=uuid.uuid4(),
                min_value=Decimal("0.00"),
                max_value=None,
                rate_percent=Decimal("0.0000"),
                minimum_premium=Decimal("7500.00"),
                display_label="Motor Third Party Flat Annual Tariff",
            )
        ],
    )
    result = calculate_premium(rate_table=rt, inputs={})
    assert result.net_premium == Decimal("7500.00")


def test_seed_motor_tiers_normalizes_thresholds_and_rate_percent(db: object) -> None:
    from sqlmodel import Session

    from app.models import Insurer, PricingStrategy, Product
    from app.seeds.rate_tables_data import seed_rate_tables

    assert isinstance(db, Session)
    insurer = Insurer(name=f"Motor Seed Test {uuid.uuid4()}")
    db.add(insurer)
    db.commit()
    db.refresh(insurer)

    product = Product(
        name="Motor Private Comprehensive Test",
        class_of_insurance="Motor Private",
        insurer_id=insurer.id,
        pricing_strategy=PricingStrategy.FIXED_TIERED,
        default_commission_rate=10.0,
        pricing_rules={
            "tiers": [
                {"max": 1500000, "rate": 5.0, "min": 60000},
                {"max": 2500000, "rate": 4.0, "min": 75000},
                {"max": None, "rate": 3.0, "min": 0},
            ]
        },
    )
    db.add(product)
    db.commit()
    db.refresh(product)

    seeded = seed_rate_tables(db, {product.name: product})
    assert len(seeded) == 1
    rt = seeded[0]

    res_2m = calculate_premium(
        rate_table=rt,
        inputs={"sum_insured": "2000000.00"},
        validate_inputs=False,
    )
    assert res_2m.net_premium == Decimal("80000.00")

    res_1m = calculate_premium(
        rate_table=rt,
        inputs={"sum_insured": "1000000.00"},
        validate_inputs=False,
    )
    assert res_1m.net_premium == Decimal("60000.00")


def test_multi_component_fire_and_perils_reads_db_benefits() -> None:
    rt = _make_rate_table(
        class_of_insurance="Fire & Special Perils",
        pricing_method=PricingMethod.MULTI_COMPONENT,
        benefits=[
            RateBenefit(
                rate_table_version_id=uuid.uuid4(),
                code="buildings",
                name="Buildings",
                calculation_type=BenefitCalculationType.PERCENTAGE,
                rate_value=Decimal("0.0020"),
                is_mandatory=False,
            ),
            RateBenefit(
                rate_table_version_id=uuid.uuid4(),
                code="machinery",
                name="Machinery",
                calculation_type=BenefitCalculationType.PERCENTAGE,
                rate_value=Decimal("0.0040"),
                is_mandatory=False,
            ),
            RateBenefit(
                rate_table_version_id=uuid.uuid4(),
                code="stock",
                name="Stock",
                calculation_type=BenefitCalculationType.PERCENTAGE,
                rate_value=Decimal("0.0050"),
                is_mandatory=False,
            ),
        ],
        brackets=[
            RateBracket(
                rate_table_version_id=uuid.uuid4(),
                min_value=Decimal("0.00"),
                max_value=None,
                rate_percent=Decimal("0.0000"),
                minimum_premium=Decimal("10000.00"),
                display_label="Minimum Premium",
            )
        ],
    )
    result = calculate_premium(
        rate_table=rt,
        inputs={
            "buildings_sum_insured": "10000000.00",
            "plant_machinery_sum_insured": "5000000.00",
            "stock_sum_insured": "2000000.00",
        },
        validate_inputs=False,
    )
    # 10M * 0.0020 = 20000; 5M * 0.0040 = 20000; 2M * 0.0050 = 10000 -> 50000.00
    assert result.net_premium == Decimal("50000.00")


def test_wage_roll_reads_db_benefits_and_min_premium() -> None:
    rt = _make_rate_table(
        class_of_insurance="WIBA / Employers Liability",
        pricing_method=PricingMethod.WAGE_ROLL,
        benefits=[
            RateBenefit(
                rate_table_version_id=uuid.uuid4(),
                code="clerical",
                name="Clerical Staff",
                calculation_type=BenefitCalculationType.PERCENTAGE,
                rate_value=Decimal("0.0030"),
                is_mandatory=False,
            ),
            RateBenefit(
                rate_table_version_id=uuid.uuid4(),
                code="artisan",
                name="Artisan Staff",
                calculation_type=BenefitCalculationType.PERCENTAGE,
                rate_value=Decimal("0.0100"),
                is_mandatory=False,
            ),
            RateBenefit(
                rate_table_version_id=uuid.uuid4(),
                code="hazardous",
                name="Hazardous Staff",
                calculation_type=BenefitCalculationType.PERCENTAGE,
                rate_value=Decimal("0.0200"),
                is_mandatory=False,
            ),
        ],
        brackets=[
            RateBracket(
                rate_table_version_id=uuid.uuid4(),
                min_value=Decimal("0.00"),
                max_value=None,
                rate_percent=Decimal("0.0000"),
                minimum_premium=Decimal("15000.00"),
                display_label="Minimum Premium",
            )
        ],
    )
    result = calculate_premium(
        rate_table=rt,
        inputs={
            "clerical_payroll": "2000000.00",
            "artisan_payroll": "1000000.00",
            "hazardous_payroll": "500000.00",
        },
        validate_inputs=False,
    )
    # 2M * 0.0030 = 6000; 1M * 0.0100 = 10000; 500k * 0.0200 = 10000 -> 26000.00
    assert result.net_premium == Decimal("26000.00")


def test_limit_of_indemnity_reads_db_bracket() -> None:
    rt = _make_rate_table(
        class_of_insurance="Professional Indemnity",
        pricing_method=PricingMethod.LIMIT_OF_INDEMNITY,
        brackets=[
            RateBracket(
                rate_table_version_id=uuid.uuid4(),
                min_value=Decimal("0.00"),
                max_value=None,
                rate_percent=Decimal("0.0060"),
                minimum_premium=Decimal("25000.00"),
                display_label="Professional Indemnity",
            )
        ],
    )
    result = calculate_premium(
        rate_table=rt,
        inputs={"limit_of_indemnity": "10000000.00"},
        validate_inputs=False,
    )
    # 10M * 0.0060 = 60000.00
    assert result.net_premium == Decimal("60000.00")
