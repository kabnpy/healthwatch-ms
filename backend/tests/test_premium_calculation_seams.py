from decimal import Decimal

from app.models import (
    BenefitCalculationType,
    PricingMethod,
    RateBenefit,
    RateBracket,
    RateTableStatus,
    RateTableVersion,
)
from app.services.premium_calculation import calculate_premium


def _make_motor_rate_table() -> RateTableVersion:
    rt = RateTableVersion(
        class_of_insurance="Motor Private",
        pricing_method=PricingMethod.BRACKETED_PERCENTAGE,
        status=RateTableStatus.PUBLISHED,
        version_number=1,
        source_reference="Test Motor Tariff",
    )
    rt.brackets = [
        RateBracket(
            min_value=Decimal("0"),
            max_value=Decimal("5000000"),
            rate_percent=Decimal("0.04"),
            minimum_premium=Decimal("30000.00"),
        )
    ]
    rt.benefits = [
        RateBenefit(
            code="excess_protector",
            name="Excess Protector",
            calculation_type=BenefitCalculationType.PERCENTAGE,
            rate_value=Decimal("0.005"),
            is_mandatory=False,
            is_complimentary=False,
        )
    ]
    return rt


def test_preliminary_motor_private_quote_without_asset_identity_and_with_optional_riders() -> (
    None
):
    rt = _make_motor_rate_table()
    result = calculate_premium(
        inputs={
            "sum_insured": "2500000",
            "selected_benefits": ["excess_protector"],
        },
        rate_table=rt,
    )
    assert result.basic_premium == Decimal("100000.00")
    assert result.net_premium == Decimal("112500.00")
    benefit_codes = [b["code"] for b in result.calculation_detail["benefits"]]
    assert "excess_protector" in benefit_codes


def test_taxes_dict_excludes_internal_summary_and_boolean_keys() -> None:
    rt = _make_motor_rate_table()
    result = calculate_premium(
        inputs={"sum_insured": "2500000"},
        rate_table=rt,
    )
    taxes = result.calculation_detail["taxes"]
    assert set(taxes.keys()) == {"training_levy", "phcf", "stamp_duty"}
    assert "total_taxes" not in taxes
    assert "stamp_duty_exempt" not in taxes
