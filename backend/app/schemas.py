import json
from decimal import Decimal
from typing import Annotated, Any, Literal

import pydantic
from pydantic import BaseModel, ConfigDict, Field, field_validator


class StatutoryTaxes(BaseModel):
    training_levy: Decimal = Field(default=Decimal("0.00"))
    phcf: Decimal = Field(default=Decimal("0.00"))
    stamp_duty: Decimal = Field(default=Decimal("0.00"))


class FinancialBreakdown(BaseModel):
    basic_premium: Decimal = Field(default=Decimal("0.00"))
    net_premium: Decimal = Field(default=Decimal("0.00"))
    taxes: StatutoryTaxes = Field(default_factory=StatutoryTaxes)
    total_taxes: Decimal = Field(default=Decimal("0.00"))
    stamp_duty_exempt: bool = False
    commission_amount: Decimal = Field(default=Decimal("0.00"))
    total_premium: Decimal = Field(default=Decimal("0.00"))
    components: list[dict[str, Any]] = Field(default_factory=list)
    benefits: list[dict[str, Any]] = Field(default_factory=list)
    prorata_info: dict[str, Any] | None = None


class MotorVehicleDetails(BaseModel):
    registration_number: str = Field(..., min_length=1)
    make: str = Field(..., min_length=1)
    year_of_manufacture: int | None = None
    sum_insured: Decimal = Field(default=Decimal("0"))

    @field_validator("sum_insured", mode="before")
    @classmethod
    def parse_sum_insured(cls, v: Any) -> Decimal:
        from app.utils import parse_decimal

        return parse_decimal(v)


class MotorExtensions(BaseModel):
    pvt: bool = False
    excess_protector: bool = False
    om_rescue_plus: bool = False
    passenger_liability: bool = False


class MotorPrivateRiskDetails(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    vehicle: MotorVehicleDetails
    extensions: MotorExtensions = Field(default_factory=MotorExtensions)
    # Terms as plain text/markdown
    benefits_and_limits: str = ""
    excesses: str = ""
    special_clauses: str = ""

class DomesticPackageRiskDetails(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    buildings_sum_insured: Decimal = Field(default=Decimal("0.00"))
    contents_sum_insured: Decimal = Field(default=Decimal("0.00"))
    all_risks_valuables: Decimal = Field(default=Decimal("0.00"))
    domestic_servants_indoor: int = Field(default=0)
    domestic_servants_outdoor: int = Field(default=0)
    owners_liability_limit: Decimal = Field(default=Decimal("0.00"))

    @field_validator(
        "buildings_sum_insured",
        "contents_sum_insured",
        "all_risks_valuables",
        "owners_liability_limit",
        mode="before",
    )
    @classmethod
    def parse_money(cls, v: Any) -> Decimal:
        from app.utils import parse_decimal

        return parse_decimal(v)


class WIBARiskDetails(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    clerical_payroll: Decimal = Field(default=Decimal("0.00"))
    artisan_payroll: Decimal = Field(default=Decimal("0.00"))
    hazardous_payroll: Decimal = Field(default=Decimal("0.00"))
    employee_count: int = Field(default=1)

    @field_validator(
        "clerical_payroll", "artisan_payroll", "hazardous_payroll", mode="before"
    )
    @classmethod
    def parse_payroll(cls, v: Any) -> Decimal:
        from app.utils import parse_decimal

        return parse_decimal(v)


class FirePerilsRiskDetails(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    buildings_sum_insured: Decimal = Field(default=Decimal("0.00"))
    plant_machinery_sum_insured: Decimal = Field(default=Decimal("0.00"))
    stock_sum_insured: Decimal = Field(default=Decimal("0.00"))
    include_special_perils: bool = Field(default=True)

    @field_validator(
        "buildings_sum_insured",
        "plant_machinery_sum_insured",
        "stock_sum_insured",
        mode="before",
    )
    @classmethod
    def parse_fire_si(cls, v: Any) -> Decimal:
        from app.utils import parse_decimal

        return parse_decimal(v)


class MarineCargoRiskDetails(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    cif_value: Decimal = Field(default=Decimal("0.00"))
    origin_port: str = Field(default="")
    destination_port: str = Field(default="Mombasa")
    clause: str = Field(default="Clause A")

    @field_validator("cif_value", mode="before")
    @classmethod
    def parse_cif(cls, v: Any) -> Decimal:
        from app.utils import parse_decimal

        return parse_decimal(v)


class MedicalRiskDetails(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    inpatient_limit: Decimal = Field(default=Decimal("1000000.00"))
    principal_age: int = Field(default=30)
    has_spouse: bool = Field(default=False)
    spouse_age: int | None = Field(default=None)
    children_count: int = Field(default=0)
    include_outpatient: bool = Field(default=False)
    outpatient_limit: Decimal = Field(default=Decimal("50000.00"))

    @field_validator("inpatient_limit", "outpatient_limit", mode="before")
    @classmethod
    def parse_med_limits(cls, v: Any) -> Decimal:
        from app.utils import parse_decimal

        return parse_decimal(v)


class SystemInfo(BaseModel):
    app_name: str = "HealthWatch MS"
    environment: str
    currency: str = "KES"
    timezone: str = "UTC"
    version: str = "0.1.0"
    status: str = "operational"
