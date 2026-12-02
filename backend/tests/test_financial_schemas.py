from decimal import Decimal

from app.schemas import FinancialBreakdown, StatutoryTaxes


def test_canonical_financial_breakdown() -> None:
    fb = FinancialBreakdown(
        basic_premium=Decimal("50000.00"),
        net_premium=Decimal("55000.00"),
        taxes=StatutoryTaxes(
            training_levy=Decimal("110.00"),
            phcf=Decimal("137.50"),
            stamp_duty=Decimal("40.00"),
        ),
        total_taxes=Decimal("287.50"),
        stamp_duty_exempt=False,
        commission_amount=Decimal("5500.00"),
        total_premium=Decimal("55287.50"),
        benefits=[
            {
                "code": "excess_protector",
                "name": "Excess Protector",
                "amount": "5000.00",
            }
        ],
    )
    dumped = fb.model_dump(mode="json")
    assert set(dumped["taxes"].keys()) == {"training_levy", "phcf", "stamp_duty"}
    assert dumped["total_premium"] == "55287.50"
    assert dumped["stamp_duty_exempt"] is False
