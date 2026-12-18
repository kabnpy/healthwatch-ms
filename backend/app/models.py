import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Literal
from zoneinfo import ZoneInfo

from pydantic import ConfigDict, EmailStr
from sqlalchemy import JSON, Column, DateTime, Numeric
from sqlmodel import Field, Relationship, SQLModel
from sqlmodel._compat import SQLModelConfig

# ==========================================
# Mixins
# ==========================================


NAIROBI_TZ = ZoneInfo("Africa/Nairobi")


def get_datetime_utc() -> datetime:
    """Return the current time as a timezone-aware UTC datetime.

    Returns:
        The current UTC datetime with tzinfo set.
    """
    return datetime.now(UTC)


def get_nairobi_today(now_utc: datetime | None = None) -> date:
    """Return the current business date in Africa/Nairobi (EAT, UTC+3)."""
    ref = now_utc or get_datetime_utc()
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=UTC)
    return ref.astimezone(NAIROBI_TZ).date()


class AuditMixin(SQLModel):
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column_kwargs={"onupdate": get_datetime_utc},
    )

    deleted_at: datetime | None = Field(default=None, index=True)
    deleted_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )


# ==========================================
# Enums
# ==========================================


class UserRole(str, Enum):
    ADMIN = "Admin"
    AGENT = "Agent"
    FINANCE = "Finance"
    VIEWER = "Viewer"


class ClientStatus(str, Enum):
    ENQUIRY = "enquiry"
    ACTIVE = "active"
    INACTIVE = "inactive"


class PartyRelationshipRole(str, Enum):
    DIRECTOR = "director"
    CONTACT = "contact"
    POLICYHOLDER = "policyholder"
    INSURED = "insured"
    DEPENDANT = "dependant"
    MEMBER = "member"
    PAYER = "payer"
    INTERESTED_PARTY = "interested_party"


class KycStatus(str, Enum):
    MISSING = "missing"
    COLLECTED = "collected"
    REJECTED = "rejected"
    VERIFIED = "verified"
    EXPIRED = "expired"


class PolicyStatus(str, Enum):
    ACTIVE = "Active"
    EXPIRED = "Expired"
    CANCELLED = "Cancelled"
    LAPSED = "Lapsed"


class PolicyTermStatus(str, Enum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    LAPSED = "lapsed"
    SUPERSEDED = "superseded"


class WorkQueueCategory(str, Enum):
    EXPIRY = "expiry"
    OVERDUE_RENEWAL = "overdue_renewal"
    QUOTATION_DECISION = "quotation_decision"
    PLACEMENT_CONFIRMATION = "placement_confirmation"
    MISSING_DOCUMENT = "missing_document"
    PAYMENT_VERIFICATION = "payment_verification"
    OUTSTANDING_PREMIUM = "outstanding_premium"
    CLAIM = "claim"
    GENERAL_FOLLOWUP = "general_followup"


class WorkQueueStatus(str, Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class QuotationStatus(str, Enum):
    OPEN = "open"
    ACCEPTED = "accepted"
    PLACED = "placed"
    LOST = "lost"
    EXPIRED = "expired"


class QuotationSourceType(str, Enum):
    EXTERNAL_CARRIER_OFFER = "external_carrier_offer"
    SCHEDULE_QUOTE = "schedule_quote"
    NEGOTIATED_OVERRIDE = "negotiated_override"


class PlacementEntryPath(str, Enum):
    DIRECT = "direct"
    FROM_QUOTATION = "from_quotation"


class PlacementStatus(str, Enum):
    DRAFT = "draft"
    CLIENT_INSTRUCTED = "client_instructed"
    SUBMITTED_TO_CARRIER = "submitted_to_carrier"
    CONFIRMED = "confirmed"
    DECLINED = "declined"
    CANCELLED = "cancelled"


class TransactionType(str, Enum):
    NEW_BUSINESS = "New Business"
    RENEWAL = "Renewal"
    ENDORSEMENT = "Endorsement"
    CANCELLATION = "Cancellation"


class RiskNoteStatus(str, Enum):
    DRAFT = "Draft"
    ISSUED = "Issued"
    REPLACED = "Replaced"  # superseded by a newer note on same policy
    CANCELLED = "Cancelled"


class RenewalStatus(str, Enum):
    AWAITING_CARRIER = "awaiting_carrier"
    CARRIER_RECEIVED = "carrier_received"
    CLIENT_INVITED = "client_invited"
    CHANGES_REQUESTED = "changes_requested"
    PAID = "paid"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class InvoiceStatus(str, Enum):
    UNPAID = "Unpaid"
    PARTIAL = "Partial"
    PAID = "Paid"
    CANCELLED = "Cancelled"


class PaymentMethod(str, Enum):
    MPESA = "mpesa"
    CHEQUE = "cheque"
    BANK_TRANSFER = "bank_transfer"
    IPF = "ipf"
    CASH = "cash"


class PaymentStatus(str, Enum):
    ACTIVE = "active"
    REVERSED = "reversed"


class PaymentAllocationStatus(str, Enum):
    ACTIVE = "active"
    REVERSED = "reversed"


class ActivityType(str, Enum):
    NOTE = "note"
    CALL = "call"
    EMAIL = "email"
    MEETING = "meeting"
    REMINDER = "reminder"
    SYSTEM = "system"


class RateTableStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    RETIRED = "retired"


class PricingMethod(str, Enum):
    BRACKETED_PERCENTAGE = "bracketed_percentage"
    MULTI_COMPONENT = "multi_component"
    FIXED_TIER = "fixed_tier"
    WAGE_ROLL = "wage_roll"
    LIMIT_OF_INDEMNITY = "limit_of_indemnity"
    PACKAGED = "packaged"


class BenefitCalculationType(str, Enum):
    PERCENTAGE = "percentage"
    FIXED_AMOUNT = "fixed_amount"


class BusinessEvent(str, Enum):
    NEW_BUSINESS = "new_business"
    RENEWAL = "renewal"
    COVER_CHANGE = "cover_change"


class IPFStatus(str, Enum):
    PENDING_DEPOSIT = "pending_deposit"
    GUARANTEED = "guaranteed"
    DISBURSED = "disbursed"
    CANCELLED = "cancelled"


class ProductLine(str, Enum):
    MOTOR_COMPREHENSIVE = "motor_comprehensive"
    MOTOR_THIRD_PARTY = "motor_third_party"
    DOMESTIC_PACKAGE = "domestic_package"
    MEDICAL = "medical"
    WIBA = "wiba"
    FIRE = "fire"
    BURGLARY = "burglary"
    ALL_RISKS = "all_risks"
    PERSONAL_ACCIDENT = "personal_accident"
    GOLFERS = "golfers"
    PROFESSIONAL_INDEMNITY = "professional_indemnity"
    PUBLIC_LIABILITY = "public_liability"


class DocumentJobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class DocumentJobResourceType(str, Enum):
    RISK_NOTE = "risk_note"
    INVITATION = "invitation"
    QUOTATION = "quotation"
    INVOICE = "invoice"
    CREDIT_NOTE = "credit_note"
    INVOICE_BATCH = "invoice_batch"
    STATEMENT = "statement"
    SETTLEMENT_CONFIRMATION = "settlement_confirmation"


class ClaimStatus(str, Enum):
    INTIMATED = "intimated"
    DOCUMENTS_PENDING = "documents_pending"
    ADJUSTER_APPOINTED = "adjuster_appointed"
    REPAIRS_AUTHORIZED = "repairs_authorized"
    DISCHARGE_VOUCHER = "discharge_voucher"
    SETTLED = "settled"
    DECLINED = "declined"
    CLOSED = "closed"


class DocumentEntityType(str, Enum):
    CLIENT = "Client"
    POLICY = "Policy"
    RENEWAL = "Renewal"
    CLAIM = "Claim"
    USER = "User"
    RISK_NOTE = "RiskNote"
    PAYMENT = "Payment"


class DocumentType(str, Enum):
    KRA_PIN_CERTIFICATE = "kra_pin_certificate"
    NATIONAL_ID_PASSPORT = "national_id_passport"
    CERTIFICATE_OF_INCORPORATION = "certificate_of_incorporation"
    UTILITY_BILL = "utility_bill"
    LOGBOOK = "logbook"
    VALUATION_REPORT = "valuation_report"
    POLICY_SCHEDULE = "policy_schedule"
    COVER_NOTE = "cover_note"
    CARRIER_RENEWAL_NOTICE = "carrier_renewal_notice"
    PROOF_OF_PAYMENT = "proof_of_payment"
    INSURER_RECEIPT = "insurer_receipt"
    IPF_COMMITMENT_LETTER = "ipf_commitment_letter"
    POLICE_ABSTRACT = "police_abstract"
    ACCIDENT_PHOTOS = "accident_photos"
    REPAIR_ESTIMATE = "repair_estimate"
    CLAIM_FORM = "claim_form"
    OTHER = "other"


# ==========================================
# Common Models
# ==========================================


class Message(SQLModel):
    message: str


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


class TokenPayload(SQLModel):
    sub: str | None = None


# ==========================================
# User Models
# ==========================================


class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_superuser: bool = False
    full_name: str | None = Field(default=None, max_length=255)
    role: UserRole = Field(default=UserRole.VIEWER)
    can_access_kyc: bool = Field(default=False)
    can_access_medical: bool = Field(default=False)


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)


class UserUpdate(SQLModel):
    email: EmailStr | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    is_active: bool | None = None
    is_superuser: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    role: UserRole | None = None
    can_access_kyc: bool | None = None
    can_access_medical: bool | None = None


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str


class UserPublic(UserBase):
    id: uuid.UUID


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


# ==========================================
# Insurer & Product Models
# ==========================================


class InsurerBase(AuditMixin, SQLModel):
    model_config = ConfigDict(validate_assignment=True)  # type: ignore
    name: str = Field(unique=True, index=True)
    email: str | None = None
    phone: str | None = None


class InsurerCreate(InsurerBase):
    pass


class InsurerUpdate(SQLModel):
    name: str | None = None
    email: str | None = None
    phone: str | None = None


class InsurerPublic(InsurerBase):
    id: uuid.UUID


class Insurer(InsurerBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    products: list[Product] = Relationship(back_populates="insurer")
    rate_tables: list[RateTableVersion] = Relationship(back_populates="insurer")
    commission_schedules: list[CommissionSchedule] = Relationship(
        back_populates="insurer"
    )


class InsurersPublic(SQLModel):
    data: list[InsurerPublic]
    count: int


class ProductBase(AuditMixin, SQLModel):
    @property
    def is_medical(self) -> bool:
        return "medical" in self.class_of_insurance.casefold()

    insurer_id: uuid.UUID = Field(foreign_key="insurer.id", index=True)
    name: str
    class_of_insurance: str  # "Motor Private", "Fire"
    product_details: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    is_manual_pricing: bool = Field(default=False)
    default_renewable: bool = Field(default=True)
    default_commission_rate: Decimal = Field(
        default=Decimal("10.00"), max_digits=5, decimal_places=2
    )
    # Text templates for document terms
    default_benefits_and_limits: str | None = None
    default_excesses: str | None = None
    default_special_clauses: str | None = None


class ProductCreate(ProductBase):
    pass


class ProductUpdate(SQLModel):
    insurer_id: uuid.UUID | None = None
    name: str | None = None
    class_of_insurance: str | None = None
    product_details: dict[str, Any] | None = None
    is_manual_pricing: bool | None = None
    default_commission_rate: Decimal | None = None


class ProductPublic(ProductBase):
    id: uuid.UUID
    insurer: InsurerPublic | None = None


class Product(ProductBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    insurer: Insurer = Relationship(
        back_populates="products",
        sa_relationship_kwargs={"lazy": "selectin"},
    )
    policies: list[Policy] = Relationship(back_populates="product")


class ProductsPublic(SQLModel):
    data: list[ProductPublic]
    count: int


# ==========================================
# Client Models
# ==========================================


class ClientBase(AuditMixin, SQLModel):
    model_config = ConfigDict(validate_assignment=True)  # type: ignore
    client_type: str = Field(default="Individual")
    status: ClientStatus = Field(default=ClientStatus.ACTIVE)
    name: str = Field(index=True)
    kra_pin: str | None = Field(default=None, unique=True, index=True)
    email: str | None = None
    phone: str
    physical_address: str | None = None
    postal_number: str | None = None
    postal_code: str | None = None
    town: str | None = None
    enquiry_purpose: str | None = Field(default=None, max_length=500)
    source_reference: str | None = Field(default=None, index=True, max_length=128)
    privacy_notice_acknowledged_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    privacy_lawful_basis: str | None = Field(default=None, max_length=255)
    contacts: list[dict[str, Any]] = Field(default_factory=list, sa_type=JSON)


class ClientCreate(ClientBase):
    pass


class ClientUpdate(SQLModel):
    client_type: str | None = None
    status: ClientStatus | None = None
    name: str | None = None
    kra_pin: str | None = None
    email: str | None = None
    phone: str | None = None
    physical_address: str | None = None
    postal_number: str | None = None
    postal_code: str | None = None
    town: str | None = None
    enquiry_purpose: str | None = None
    source_reference: str | None = None
    privacy_notice_acknowledged_at: datetime | None = None
    privacy_lawful_basis: str | None = None
    contacts: list[dict[str, Any]] | None = None


class ClientPublic(ClientBase):
    id: uuid.UUID
    active_policy_count: int = 0


class Client(ClientBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    policies: list[Policy] = Relationship(back_populates="client")
    invoices: list[Invoice] = Relationship(back_populates="client")
    activities: list[Activity] = Relationship(
        back_populates="client",
        sa_relationship_kwargs={"lazy": "selectin"},
    )
    payment_records: list[PaymentRecord] = Relationship(
        back_populates="client",
        sa_relationship_kwargs={"lazy": "selectin"},
    )


class ClientsPublic(SQLModel):
    data: list[ClientPublic]
    count: int


# ==========================================
# Policy & Risk Note Models
# ==========================================


class PolicyBase(AuditMixin, SQLModel):
    model_config = ConfigDict(validate_assignment=True)  # type: ignore
    policy_number: str = Field(unique=True, index=True)
    internal_reference: str | None = Field(
        default=None, unique=True, index=True, max_length=64
    )
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    product_id: uuid.UUID | None = Field(
        default=None, foreign_key="product.id", index=True
    )
    predecessor_policy_id: uuid.UUID | None = Field(
        default=None, foreign_key="policy.id", index=True
    )
    status: PolicyStatus = Field(default=PolicyStatus.ACTIVE)
    # inception_date = when this policy was first taken out. Never changes.
    inception_date: date = Field(default_factory=date.today)
    is_renewable: bool | None = Field(default=None)
    policy_number_history: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON)
    )


class PolicyCreate(PolicyBase):
    pass


class PolicyCreateExtended(PolicyCreate):
    coverage_start: date = Field(default_factory=date.today)
    coverage_end: date
    cover_snapshot: dict[str, Any] = Field(default_factory=dict)


class EndorsementCreate(SQLModel):
    cover_snapshot: dict[str, Any]
    change_description: str
    effective_date: date | None = None


class PolicyUpdate(SQLModel):
    policy_number: str | None = None
    client_id: uuid.UUID | None = None
    product_id: uuid.UUID | None = None
    status: PolicyStatus | None = None
    inception_date: date | None = None


class Policy(PolicyBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    client: Client = Relationship(back_populates="policies")
    product: Product | None = Relationship(back_populates="policies")
    risk_notes: list[RiskNote] = Relationship(
        back_populates="policy",
        sa_relationship_kwargs={
            "order_by": "RiskNote.effective_date.desc(), RiskNote.created_at.desc()",
            "lazy": "selectin",
        },
    )
    claims: list[Claim] = Relationship(back_populates="policy")
    vehicles: list[Vehicle] = Relationship(
        back_populates="policy",
        sa_relationship_kwargs={"lazy": "selectin"},
    )
    renewals: list[Renewal] = Relationship(
        back_populates="policy",
        sa_relationship_kwargs={
            "order_by": "Renewal.renewal_period_start.desc()",
            "lazy": "selectin",
        },
    )
    activities: list[Activity] = Relationship(
        back_populates="policy",
        sa_relationship_kwargs={"lazy": "selectin"},
    )


class PolicyPublic(PolicyBase):
    id: uuid.UUID
    product: ProductPublic | None = None
    active_note: RiskNotePublic | None = None
    active_calculation: PremiumCalculationPublic | None = None
    coverage_start: date | None = None
    coverage_end: date | None = None
    vehicles: list[VehiclePublic] = []


class PoliciesPublic(SQLModel):
    data: list[PolicyPublic]
    count: int


# ==========================================
# Vehicle Models (Motor Policy Asset)
# ==========================================


class VehicleBase(AuditMixin, SQLModel):
    policy_id: uuid.UUID = Field(foreign_key="policy.id", index=True)
    registration_number: str = Field(index=True)
    make: str
    model: str
    year_of_manufacture: int
    insured_value: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    chassis_number: str | None = None
    engine_number: str | None = None


class VehicleCreate(VehicleBase):
    pass


class VehicleUpdate(SQLModel):
    registration_number: str | None = None
    make: str | None = None
    model: str | None = None
    year_of_manufacture: int | None = None
    insured_value: Decimal | None = None
    chassis_number: str | None = None
    engine_number: str | None = None


class VehiclePublic(VehicleBase):
    id: uuid.UUID


class Vehicle(VehicleBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    policy: Policy = Relationship(back_populates="vehicles")


class VehiclesPublic(SQLModel):
    data: list[VehiclePublic]
    count: int


class RiskNoteBase(AuditMixin, SQLModel):
    policy_id: uuid.UUID = Field(foreign_key="policy.id", index=True)
    risk_note_number: str | None = Field(default=None, unique=True, index=True)
    transaction_type: TransactionType
    status: RiskNoteStatus = Field(default=RiskNoteStatus.DRAFT)
    previous_risk_note_id: uuid.UUID | None = Field(
        default=None, foreign_key="risknote.id", index=True
    )
    created_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )
    effective_date: date = Field(default_factory=date.today, index=True)
    coverage_start: date
    coverage_end: date
    net_premium: Decimal = Field(
        default=Decimal("0.00"), sa_column=Column(Numeric(precision=15, scale=2))
    )
    commission_amount: Decimal = Field(
        default=Decimal("0.00"), sa_column=Column(Numeric(precision=15, scale=2))
    )
    total_amount: Decimal = Field(
        default=Decimal("0.00"), sa_column=Column(Numeric(precision=15, scale=2))
    )
    cover_snapshot: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)


class RiskNoteCreate(RiskNoteBase):
    financial_breakdown: dict[str, Any] = Field(default_factory=dict)
    special_clauses: list[str] = Field(default_factory=list)


class RiskNoteUpdate(SQLModel):
    transaction_type: TransactionType | None = None
    risk_note_number: str | None = None
    status: RiskNoteStatus | None = None
    previous_risk_note_id: uuid.UUID | None = None
    effective_date: date | None = None
    coverage_start: date | None = None
    coverage_end: date | None = None
    net_premium: Decimal | None = None
    financial_breakdown: dict[str, Any] | None = None
    commission_amount: Decimal | None = None
    total_amount: Decimal | None = None
    special_clauses: list[str] | None = None
    cover_snapshot: dict[str, Any] | None = None


class RiskNoteRevisionCreate(SQLModel):
    special_clauses: list[str]
    cover_snapshot: dict[str, Any] | None = None


class RiskNotePublic(RiskNoteBase):
    id: uuid.UUID
    policy: PolicyPublic | None = None
    financial_breakdown: dict[str, Any] = Field(default_factory=dict)
    special_clauses: list[str] = Field(default_factory=list)
    invoice_line_items: list[InvoiceLineItemPublic] = []


class RiskNote(RiskNoteBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    policy: Policy = Relationship(back_populates="risk_notes")
    invoice_line_items: list[InvoiceLineItem] = Relationship(back_populates="risk_note")
    financial_breakdown: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON)
    )
    special_clauses: list[str] = Field(default_factory=list, sa_column=Column(JSON))


class RiskNotesPublic(SQLModel):
    data: list[RiskNotePublic]
    count: int


# ==========================================
# Financial Models
# ==========================================


class InvoiceBase(AuditMixin, SQLModel):
    model_config = ConfigDict(validate_assignment=True)  # type: ignore
    invoice_number: str = Field(unique=True, index=True)
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    date_issued: date = Field(default_factory=date.today)
    due_date: date | None = None
    status: InvoiceStatus = Field(default=InvoiceStatus.UNPAID)
    total_amount: Decimal = Field(
        default=Decimal("0.0"), sa_column=Column(Numeric(precision=15, scale=2))
    )
    balance_due: Decimal = Field(
        default=Decimal("0.0"), sa_column=Column(Numeric(precision=15, scale=2))
    )
    notes: str | None = None


class InvoiceCreate(InvoiceBase):
    pass


class InvoiceBulkCreate(SQLModel):
    client_id: uuid.UUID
    risk_note_ids: list[uuid.UUID]
    date_issued: date = Field(default_factory=date.today)
    notes: str | None = None


class InvoiceUpdate(SQLModel):
    invoice_number: str | None = None
    due_date: date | None = None
    status: InvoiceStatus | None = None
    total_amount: Decimal | None = None
    balance_due: Decimal | None = None
    notes: str | None = None


class Invoice(InvoiceBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    client: Client = Relationship(back_populates="invoices")
    line_items: list[InvoiceLineItem] = Relationship(back_populates="invoice")
    payment_allocations: list[PaymentAllocation] = Relationship(
        back_populates="invoice"
    )


class InvoiceLineItemBase(SQLModel):
    invoice_id: uuid.UUID = Field(foreign_key="invoice.id", index=True)
    risk_note_id: uuid.UUID = Field(foreign_key="risknote.id", index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    description: str | None = None


class InvoiceLineItemCreate(InvoiceLineItemBase):
    pass


class InvoiceLineItem(InvoiceLineItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    invoice: Invoice = Relationship(back_populates="line_items")
    risk_note: RiskNote = Relationship(back_populates="invoice_line_items")


class InvoiceLineItemPublic(InvoiceLineItemBase):
    id: uuid.UUID


class InvoicePublic(InvoiceBase):
    id: uuid.UUID
    line_items: list[InvoiceLineItemPublic] = []


class InvoicesPublic(SQLModel):
    data: list[InvoicePublic]
    count: int


class LedgerSummary(SQLModel):
    total_invoiced: Decimal
    total_paid: Decimal
    total_due: Decimal
    total_unallocated: Decimal


# ==========================================
# Claim Models
# ==========================================


class ClaimBase(AuditMixin, SQLModel):
    claim_number: str = Field(unique=True, index=True)
    policy_id: uuid.UUID = Field(foreign_key="policy.id", index=True)
    client_id: uuid.UUID | None = Field(
        default=None, foreign_key="client.id", index=True
    )
    vehicle_id: uuid.UUID | None = Field(
        default=None, foreign_key="vehicle.id", index=True
    )
    date_of_loss: date
    date_reported: date = Field(default_factory=date.today)
    description: str
    loss_type: str | None = None
    status: ClaimStatus = Field(default=ClaimStatus.INTIMATED)
    reserve_amount: Decimal = Field(
        default=Decimal("0.00"), sa_column=Column(Numeric(precision=15, scale=2))
    )
    settled_amount: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    assigned_adjuster: str | None = None
    carrier_reference: str | None = Field(default=None, max_length=128)
    claimant_name: str | None = Field(default=None, max_length=255)
    affected_subject: str | None = Field(default=None, max_length=255)
    policy_term_id: uuid.UUID | None = Field(
        default=None, foreign_key="policyterm.id", index=True
    )
    owner_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", index=True)
    next_action: str | None = Field(default=None, max_length=500)
    followup_date: date | None = None
    insurer_decision: str | None = Field(default=None, max_length=255)
    closure_outcome: str | None = Field(default=None, max_length=255)


class ClaimCreate(ClaimBase):
    pass


class ClaimUpdate(SQLModel):
    claim_number: str | None = None
    policy_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    vehicle_id: uuid.UUID | None = None
    date_of_loss: date | None = None
    date_reported: date | None = None
    description: str | None = None
    loss_type: str | None = None
    status: ClaimStatus | None = None
    reserve_amount: Decimal | None = None
    settled_amount: Decimal | None = None
    assigned_adjuster: str | None = None
    carrier_reference: str | None = None
    claimant_name: str | None = None
    affected_subject: str | None = None
    policy_term_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None
    next_action: str | None = None
    followup_date: date | None = None
    insurer_decision: str | None = None
    closure_outcome: str | None = None


class ClaimPublic(ClaimBase):
    id: uuid.UUID


class Claim(ClaimBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    policy: Policy = Relationship(back_populates="claims")
    client: Client | None = Relationship()
    vehicle: Vehicle | None = Relationship()


class ClaimsPublic(SQLModel):
    data: list[ClaimPublic]
    count: int


class PolicyClaimsAdvocacySummary(SQLModel):
    policy_id: uuid.UUID
    total_earned_premium: str
    total_settled: str
    total_open_reserves: str
    total_incurred_claims: str
    loss_ratio_percent: str
    claims_count: int
    active_claims_count: int
    closed_or_declined_count: int
    advocacy_rating: Literal["EXCELLENT", "GOOD", "HIGH_RISK"]
    advocacy_note: str


# ==========================================
# Document Models
# ==========================================


class DocumentBase(SQLModel):
    model_config = ConfigDict(validate_assignment=True)  # type: ignore
    document_type: DocumentType
    file_path: str
    mime_type: str | None = None
    uploaded_at: datetime = Field(default_factory=get_datetime_utc)


class DocumentCreate(DocumentBase):
    entity_type: DocumentEntityType
    entity_id: uuid.UUID
    doc_metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentUpdate(SQLModel):
    document_type: DocumentType | None = None
    file_path: str | None = None
    mime_type: str | None = None
    doc_metadata: dict[str, Any] | None = None


class DocumentPublic(DocumentBase):
    id: uuid.UUID
    entity_type: DocumentEntityType
    entity_id: uuid.UUID
    doc_metadata: dict[str, Any] = Field(default_factory=dict)


class Document(DocumentBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    entity_type: DocumentEntityType
    entity_id: uuid.UUID
    doc_metadata: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


class DocumentsPublic(SQLModel):
    data: list[DocumentPublic]
    count: int


# ==========================================
# Renewal Models (Workflow Engine)
# ==========================================


class RenewalBase(AuditMixin, SQLModel):
    policy_id: uuid.UUID = Field(foreign_key="policy.id", index=True)
    status: RenewalStatus = Field(default=RenewalStatus.AWAITING_CARRIER, index=True)
    version: int = Field(default=1)
    renewal_period_start: date
    renewal_period_end: date
    previous_premium: Decimal = Field(
        default=Decimal("0.00"), sa_column=Column(Numeric(precision=15, scale=2))
    )
    proposed_premium: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    agreed_premium: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    selected_calculation_id: uuid.UUID | None = Field(default=None, index=True)
    carrier_document_key: str | None = None
    carrier_received_at: datetime | None = None
    invited_at: datetime | None = None
    paid_at: datetime | None = None
    completed_at: datetime | None = None
    notes: str | None = None


class RenewalCreate(SQLModel):
    policy_id: uuid.UUID
    renewal_period_start: date
    renewal_period_end: date
    previous_premium: Decimal = Decimal("0.00")
    proposed_premium: Decimal | None = None
    target_premium: Decimal | None = None
    notes: str | None = None


class RenewalUpdate(SQLModel):
    expected_version: int = 1
    proposed_premium: Decimal | None = None
    agreed_premium: Decimal | None = None
    selected_calculation_id: uuid.UUID | None = None
    carrier_document_key: str | None = None
    notes: str | None = None


class RenewalDecision(SQLModel, table=True):
    renewal_id: uuid.UUID = Field(foreign_key="renewal.id", primary_key=True)
    version: int = Field(primary_key=True)
    stage: str
    actor_id: uuid.UUID | None = Field(default=None, foreign_key="user.id")
    document_id: uuid.UUID | None = Field(default=None, foreign_key="document.id")
    recorded_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    details: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))


class RenewalTransition(SQLModel):
    document_id: uuid.UUID | None = None
    confirmed: bool = False
    decision_note: str | None = Field(default=None, max_length=2000)
    proposed_premium: Decimal | None = Field(
        default=None, gt=0, max_digits=15, decimal_places=2
    )
    target_status: RenewalStatus
    expected_version: int = 1
    agreed_premium: Decimal | None = None
    notes: str | None = None


class RenewalBindCalculation(SQLModel):
    calculation_id: uuid.UUID
    expected_version: int = 1


class RenewalPublic(RenewalBase):
    id: uuid.UUID


class Renewal(RenewalBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    policy: Policy = Relationship(back_populates="renewals")
    activities: list[Activity] = Relationship(back_populates="renewal")


class RenewalsPublic(SQLModel):
    data: list[RenewalPublic]
    count: int


class RenewalHorizonItem(SQLModel):
    policy_id: uuid.UUID
    policy_number: str
    client_id: uuid.UUID
    client_name: str
    coverage_end: date
    days_left: int
    policy: PolicyPublic
    renewal: RenewalPublic | None = None


class RenewalHorizonResponse(SQLModel):
    model_config = SQLModelConfig(populate_by_name=True)

    overdue: list[RenewalHorizonItem] = []
    bucket_0_30: list[RenewalHorizonItem] = Field(
        default=[], alias="0_30", serialization_alias="0_30"
    )
    bucket_31_60: list[RenewalHorizonItem] = Field(
        default=[], alias="31_60", serialization_alias="31_60"
    )
    bucket_61_90: list[RenewalHorizonItem] = Field(
        default=[], alias="61_90", serialization_alias="61_90"
    )


# ==========================================
# Activity Models (Operational Timeline)
# ==========================================


class ActivityBase(SQLModel):
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    policy_id: uuid.UUID | None = Field(
        default=None, foreign_key="policy.id", index=True
    )
    renewal_id: uuid.UUID | None = Field(
        default=None, foreign_key="renewal.id", index=True
    )
    claim_id: uuid.UUID | None = Field(default=None, foreign_key="claim.id", index=True)
    activity_type: ActivityType = Field(default=ActivityType.NOTE, index=True)
    body: str
    created_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


class ActivityCreate(SQLModel):
    client_id: uuid.UUID
    policy_id: uuid.UUID | None = None
    renewal_id: uuid.UUID | None = None
    claim_id: uuid.UUID | None = None
    activity_type: ActivityType = ActivityType.NOTE
    body: str


class ActivityPublic(ActivityBase):
    id: uuid.UUID


class Activity(ActivityBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    client: Client = Relationship(back_populates="activities")
    policy: Policy | None = Relationship(back_populates="activities")
    renewal: Renewal | None = Relationship(back_populates="activities")


class ActivitiesPublic(SQLModel):
    data: list[ActivityPublic]
    count: int


# ==========================================
# Payment & Ledger Models
# ==========================================


class PaymentRecordBase(AuditMixin, SQLModel):
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    unallocated_amount: Decimal = Field(
        default=Decimal("0.00"), sa_column=Column(Numeric(precision=15, scale=2))
    )
    currency: str = Field(default="KES")
    payment_date: date = Field(default_factory=date.today)
    payment_method: PaymentMethod = Field(default=PaymentMethod.MPESA)
    reference_number: str | None = Field(default=None, index=True)
    payer_name: str | None = None
    proof_document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    status: PaymentStatus = Field(default=PaymentStatus.ACTIVE, index=True)
    reversal_of_id: uuid.UUID | None = Field(
        default=None, foreign_key="paymentrecord.id", index=True
    )
    reversal_reason: str | None = None


class InitialPaymentAllocation(SQLModel):
    invoice_id: uuid.UUID
    amount: Decimal
    risk_note_id: uuid.UUID | None = None


class PaymentRecordCreate(SQLModel):
    client_id: uuid.UUID
    amount: Decimal
    payment_date: date = Field(default_factory=date.today)
    payment_method: PaymentMethod = PaymentMethod.MPESA
    reference_number: str | None = None
    payer_name: str | None = None
    proof_document_id: uuid.UUID | None = None
    initial_allocations: list[InitialPaymentAllocation] | None = None


class PaymentRecordPublic(PaymentRecordBase):
    id: uuid.UUID


class PaymentRecord(PaymentRecordBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    client: Client = Relationship(back_populates="payment_records")
    allocations: list[PaymentAllocation] = Relationship(back_populates="payment_record")


class PaymentRecordsPublic(SQLModel):
    data: list[PaymentRecordPublic]
    count: int


class PaymentAllocationBase(SQLModel):
    payment_record_id: uuid.UUID = Field(foreign_key="paymentrecord.id", index=True)
    invoice_id: uuid.UUID = Field(foreign_key="invoice.id", index=True)
    risk_note_id: uuid.UUID | None = Field(
        default=None, foreign_key="risknote.id", index=True
    )
    amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    status: PaymentAllocationStatus = Field(
        default=PaymentAllocationStatus.ACTIVE, index=True
    )
    reversal_of_id: uuid.UUID | None = Field(
        default=None, foreign_key="paymentallocation.id", index=True
    )
    reversal_reason: str | None = None
    allocated_at: datetime = Field(default_factory=get_datetime_utc)


class PaymentAllocationCreate(SQLModel):
    payment_record_id: uuid.UUID
    invoice_id: uuid.UUID
    amount: Decimal
    risk_note_id: uuid.UUID | None = None


class PaymentAllocationPublic(PaymentAllocationBase):
    id: uuid.UUID


class PaymentAllocation(PaymentAllocationBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    payment_record: PaymentRecord = Relationship(back_populates="allocations")
    invoice: Invoice = Relationship(back_populates="payment_allocations")


class PaymentAllocationsPublic(SQLModel):
    data: list[PaymentAllocationPublic]
    count: int


class ReversalCreate(SQLModel):
    reversal_reason: str


# ==========================================
# Advisory Rating & Rate Tables (Section 4)
# ==========================================


class RateTableVersionBase(AuditMixin, SQLModel):
    insurer_id: uuid.UUID = Field(foreign_key="insurer.id", index=True)
    class_of_insurance: str = Field(index=True)
    pricing_method: PricingMethod = Field(default=PricingMethod.BRACKETED_PERCENTAGE)
    currency: str = Field(default="KES")
    version_number: int = Field(default=1)
    status: RateTableStatus = Field(default=RateTableStatus.DRAFT, index=True)
    effective_from: date = Field(default_factory=date.today)
    effective_to: date | None = None
    source_reference: str
    change_reason: str | None = None


class RateTableVersionCreate(SQLModel):
    insurer_id: uuid.UUID
    class_of_insurance: str
    pricing_method: PricingMethod = PricingMethod.BRACKETED_PERCENTAGE
    currency: str = "KES"
    version_number: int = 1
    effective_from: date = Field(default_factory=date.today)
    effective_to: date | None = None
    source_reference: str
    change_reason: str | None = None


class RateTableVersionUpdate(SQLModel):
    status: RateTableStatus | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    source_reference: str | None = None
    change_reason: str | None = None


class RateTableVersionPublic(RateTableVersionBase):
    id: uuid.UUID


class RateTableVersion(RateTableVersionBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    insurer: Insurer = Relationship(back_populates="rate_tables")
    brackets: list[RateBracket] = Relationship(back_populates="rate_table_version")
    benefits: list[RateBenefit] = Relationship(back_populates="rate_table_version")
    medical_tiers: list[MedicalTier] = Relationship(back_populates="rate_table_version")


class RateTableVersionsPublic(SQLModel):
    data: list[RateTableVersionPublic]
    count: int


class RateBracketBase(SQLModel):
    rate_table_version_id: uuid.UUID = Field(
        foreign_key="ratetableversion.id", index=True
    )
    min_value: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    max_value: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    rate_percent: Decimal = Field(sa_column=Column(Numeric(precision=5, scale=4)))
    minimum_premium: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    display_label: str


class RateBracketCreate(RateBracketBase):
    pass


class RateBracketPublic(RateBracketBase):
    id: uuid.UUID


class RateBracket(RateBracketBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    rate_table_version: RateTableVersion = Relationship(back_populates="brackets")


class RateBracketsPublic(SQLModel):
    data: list[RateBracketPublic]
    count: int


class RateBenefitBase(SQLModel):
    rate_table_version_id: uuid.UUID = Field(
        foreign_key="ratetableversion.id", index=True
    )
    code: str = Field(index=True)
    name: str
    calculation_type: BenefitCalculationType = Field(
        default=BenefitCalculationType.PERCENTAGE
    )
    rate_value: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=4)))
    is_mandatory: bool = Field(default=False)
    is_complimentary: bool = Field(default=False)
    complimentary_threshold: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )


class RateBenefitCreate(RateBenefitBase):
    pass


class RateBenefitPublic(RateBenefitBase):
    id: uuid.UUID


class RateBenefit(RateBenefitBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    rate_table_version: RateTableVersion = Relationship(back_populates="benefits")


class RateBenefitsPublic(SQLModel):
    data: list[RateBenefitPublic]
    count: int


class MedicalTierBase(SQLModel):
    rate_table_version_id: uuid.UUID = Field(
        foreign_key="ratetableversion.id", index=True
    )
    tier_code: str = Field(index=True)
    benefit_limits: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    premium: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))


class MedicalTierCreate(MedicalTierBase):
    pass


class MedicalTierPublic(MedicalTierBase):
    id: uuid.UUID


class MedicalTier(MedicalTierBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    rate_table_version: RateTableVersion = Relationship(back_populates="medical_tiers")


class MedicalTiersPublic(SQLModel):
    data: list[MedicalTierPublic]
    count: int


class TaxRateRuleBase(SQLModel):
    code: str = Field(unique=True, index=True)
    name: str
    rate_percent: Decimal = Field(sa_column=Column(Numeric(precision=5, scale=4)))
    calculation_basis: str = Field(default="base_premium")
    sequence_order: int = Field(default=1)
    is_active: bool = Field(default=True)


class TaxRateRuleCreate(TaxRateRuleBase):
    pass


class TaxRateRulePublic(TaxRateRuleBase):
    id: uuid.UUID


class TaxRateRule(TaxRateRuleBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class TaxRateRulesPublic(SQLModel):
    data: list[TaxRateRulePublic]
    count: int


class PremiumCalculationBase(SQLModel):
    policy_id: uuid.UUID = Field(foreign_key="policy.id", index=True)
    renewal_id: uuid.UUID | None = Field(
        default=None, foreign_key="renewal.id", index=True
    )
    business_event: BusinessEvent = Field(default=BusinessEvent.NEW_BUSINESS)
    rating_date: date = Field(default_factory=date.today)
    rate_table_version_id: uuid.UUID | None = Field(
        default=None, foreign_key="ratetableversion.id", index=True
    )
    input_snapshot: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    rule_provenance: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON)
    )
    calculation_detail: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON)
    )
    total_premium: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    is_selected: bool = Field(default=False)
    created_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )
    created_at: datetime = Field(default_factory=get_datetime_utc)


class PremiumCalculationCreate(SQLModel):
    policy_id: uuid.UUID
    renewal_id: uuid.UUID | None = None
    business_event: BusinessEvent = BusinessEvent.NEW_BUSINESS
    rating_date: date = Field(default_factory=date.today)
    rate_table_version_id: uuid.UUID | None = None
    input_snapshot: dict[str, Any] = Field(default_factory=dict)
    rule_provenance: dict[str, Any] = Field(default_factory=dict)
    calculation_detail: dict[str, Any] = Field(default_factory=dict)
    total_premium: Decimal
    is_selected: bool = False


class PremiumCalculationPublic(PremiumCalculationBase):
    id: uuid.UUID


class PremiumCalculation(PremiumCalculationBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class PremiumCalculationsPublic(SQLModel):
    data: list[PremiumCalculationPublic]
    count: int


# ==========================================
# Renewal Invitation Model (Section 3)
# ==========================================


class InvitationBase(SQLModel):
    renewal_id: uuid.UUID = Field(foreign_key="renewal.id", index=True)
    calculation_id: uuid.UUID = Field(foreign_key="premiumcalculation.id", index=True)
    storage_key: str | None = None
    rendered_snapshot: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON)
    )
    generated_at: datetime = Field(default_factory=get_datetime_utc)
    created_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )


class InvitationCreate(SQLModel):
    renewal_id: uuid.UUID
    calculation_id: uuid.UUID
    rendered_snapshot: dict[str, Any] = Field(default_factory=dict)
    storage_key: str | None = None


class InvitationPublic(InvitationBase):
    id: uuid.UUID


class Invitation(InvitationBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class InvitationsPublic(SQLModel):
    data: list[InvitationPublic]
    count: int


# ==========================================
# Financing & Commission Models (Section 7)
# ==========================================


class IPFAgreementBase(AuditMixin, SQLModel):
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    policy_id: uuid.UUID = Field(foreign_key="policy.id", index=True)
    invoice_id: uuid.UUID = Field(foreign_key="invoice.id", index=True)
    financier_name: str
    agreement_reference: str = Field(index=True)
    total_financed_amount: Decimal = Field(
        sa_column=Column(Numeric(precision=15, scale=2))
    )
    deposit_amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    number_of_installments: int
    monthly_installment: Decimal = Field(
        sa_column=Column(Numeric(precision=15, scale=2))
    )
    commitment_letter_document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    status: IPFStatus = Field(default=IPFStatus.PENDING_DEPOSIT, index=True)


class IPFAgreementCreate(SQLModel):
    client_id: uuid.UUID
    policy_id: uuid.UUID
    invoice_id: uuid.UUID
    financier_name: str
    agreement_reference: str
    total_financed_amount: Decimal
    deposit_amount: Decimal
    number_of_installments: int
    monthly_installment: Decimal
    commitment_letter_document_id: uuid.UUID | None = None
    status: IPFStatus = IPFStatus.PENDING_DEPOSIT


class IPFAgreementUpdate(SQLModel):
    status: IPFStatus | None = None
    commitment_letter_document_id: uuid.UUID | None = None
    financier_name: str | None = None
    agreement_reference: str | None = None


class IPFAgreementPublic(IPFAgreementBase):
    id: uuid.UUID


class IPFAgreement(IPFAgreementBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class IPFAgreementsPublic(SQLModel):
    data: list[IPFAgreementPublic]
    count: int


class CommissionScheduleBase(SQLModel):
    insurer_id: uuid.UUID = Field(foreign_key="insurer.id", index=True)
    product_line: ProductLine = Field(index=True)
    commission_rate_percent: Decimal = Field(
        sa_column=Column(Numeric(precision=5, scale=4))
    )
    withholding_tax_percent: Decimal = Field(
        default=Decimal("0.0500"), sa_column=Column(Numeric(precision=5, scale=4))
    )
    effective_from: date = Field(default_factory=date.today)
    is_active: bool = Field(default=True)


class CommissionScheduleCreate(CommissionScheduleBase):
    pass


class CommissionSchedulePublic(CommissionScheduleBase):
    id: uuid.UUID


class CommissionSchedule(CommissionScheduleBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    insurer: Insurer = Relationship(back_populates="commission_schedules")


class CommissionSchedulesPublic(SQLModel):
    data: list[CommissionSchedulePublic]
    count: int


# ==========================================
# Invoicing Batches & Document Jobs (Section 5 & 6)
# ==========================================


class InvoiceBatchBase(SQLModel):
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    billing_month: str = Field(index=True)
    batch_number: str = Field(unique=True, index=True)
    total_amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    included_invoice_ids: list[str] = Field(
        default_factory=list, sa_column=Column(JSON)
    )
    generated_at: datetime = Field(default_factory=get_datetime_utc)
    storage_key: str | None = None


class InvoiceBatchCreate(SQLModel):
    client_id: uuid.UUID
    billing_month: str
    batch_number: str
    total_amount: Decimal
    included_invoice_ids: list[str] = Field(default_factory=list)
    storage_key: str | None = None


class InvoiceBatchPublic(InvoiceBatchBase):
    id: uuid.UUID


class InvoiceBatch(InvoiceBatchBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class InvoiceBatchesPublic(SQLModel):
    data: list[InvoiceBatchPublic]
    count: int


class DocumentJobBase(SQLModel):
    resource_type: DocumentJobResourceType = Field(index=True)
    resource_id: uuid.UUID | None = Field(default=None, index=True)
    document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    status: DocumentJobStatus = Field(default=DocumentJobStatus.PENDING, index=True)
    idempotency_key: str = Field(unique=True, index=True)
    snapshot_data: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    attempt_count: int = Field(default=0)
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime = Field(default_factory=get_datetime_utc)
    updated_at: datetime = Field(default_factory=get_datetime_utc)


class DocumentJobCreate(SQLModel):
    resource_type: DocumentJobResourceType
    resource_id: uuid.UUID | None = None
    idempotency_key: str
    snapshot_data: dict[str, Any] = Field(default_factory=dict)


class DocumentJobPublic(DocumentJobBase):
    id: uuid.UUID


class DocumentJob(DocumentJobBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class DocumentJobsPublic(SQLModel):
    data: list[DocumentJobPublic]
    count: int


# ==========================================
# Agency Profile & Security Audit Models
# ==========================================


class AgencyProfileBase(SQLModel):
    agency_name: str = Field(default="Insurance Agency", max_length=255)
    legal_name: str | None = Field(default=None, max_length=255)
    tagline: str | None = Field(default="Licensed Insurance Agency", max_length=255)
    physical_address: str | None = Field(default=None, max_length=500)
    postal_address: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=255)
    accounts_email: str | None = Field(default=None, max_length=255)
    operations_email: str | None = Field(default=None, max_length=255)
    kra_pin: str | None = Field(default=None, max_length=64)
    ira_registration: str | None = Field(default=None, max_length=128)
    mpesa_paybill: str | None = Field(default=None, max_length=64)
    bank_name: str | None = Field(default=None, max_length=128)
    bank_branch: str | None = Field(default=None, max_length=128)
    bank_account_name: str | None = Field(default=None, max_length=255)
    bank_account_number: str | None = Field(default=None, max_length=64)
    bank_swift_code: str | None = Field(default=None, max_length=32)
    risk_note_prefix: str = Field(default="RN", max_length=16)
    invoice_prefix: str = Field(default="INV", max_length=16)
    credit_note_prefix: str = Field(default="CN", max_length=16)
    quotation_prefix: str = Field(default="QT", max_length=16)
    claim_prefix: str = Field(default="CLM", max_length=16)
    receipt_prefix: str = Field(default="RCP", max_length=16)
    default_reminder_days: int = Field(default=30, ge=1, le=365)
    expiry_horizon_days: list[int] = Field(
        default_factory=lambda: [30, 60, 90],
        sa_column=Column(JSON),
    )
    currency: str = Field(default="KES", max_length=8)
    business_timezone: str = Field(default="Africa/Nairobi", max_length=64)


class AgencyProfile(AuditMixin, AgencyProfileBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    singleton_key: str = Field(
        default="default", unique=True, index=True, max_length=32
    )
    updated_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )


class AgencyProfilePublic(AgencyProfileBase):
    id: uuid.UUID | None = None
    updated_by_id: uuid.UUID | None = None
    updated_at: datetime | None = None


class AgencyProfileBrandingPublic(SQLModel):
    agency_name: str
    tagline: str | None = None
    currency: str = "KES"
    business_timezone: str = "Africa/Nairobi"


class AgencyProfileUpdate(SQLModel):
    agency_name: str | None = Field(default=None, max_length=255)
    legal_name: str | None = Field(default=None, max_length=255)
    tagline: str | None = Field(default=None, max_length=255)
    physical_address: str | None = Field(default=None, max_length=500)
    postal_address: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    email: str | None = Field(default=None, max_length=255)
    accounts_email: str | None = Field(default=None, max_length=255)
    operations_email: str | None = Field(default=None, max_length=255)
    kra_pin: str | None = Field(default=None, max_length=64)
    ira_registration: str | None = Field(default=None, max_length=128)
    mpesa_paybill: str | None = Field(default=None, max_length=64)
    bank_name: str | None = Field(default=None, max_length=128)
    bank_branch: str | None = Field(default=None, max_length=128)
    bank_account_name: str | None = Field(default=None, max_length=255)
    bank_account_number: str | None = Field(default=None, max_length=64)
    bank_swift_code: str | None = Field(default=None, max_length=32)
    risk_note_prefix: str | None = Field(default=None, max_length=16)
    invoice_prefix: str | None = Field(default=None, max_length=16)
    credit_note_prefix: str | None = Field(default=None, max_length=16)
    quotation_prefix: str | None = Field(default=None, max_length=16)
    claim_prefix: str | None = Field(default=None, max_length=16)
    receipt_prefix: str | None = Field(default=None, max_length=16)
    default_reminder_days: int | None = Field(default=None, ge=1, le=365)
    expiry_horizon_days: list[int] | None = None
    currency: str | None = Field(default=None, max_length=8)
    business_timezone: str | None = Field(default=None, max_length=64)


class SecurityAuditLog(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    event_type: str = Field(index=True, max_length=64)
    actor_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", index=True)
    actor_email: str | None = Field(default=None, max_length=255)
    target_type: str = Field(index=True, max_length=64)
    target_id: str | None = Field(default=None, index=True, max_length=64)
    details: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )


class SecurityAuditLogPublic(SQLModel):
    id: uuid.UUID
    event_type: str
    actor_id: uuid.UUID | None = None
    actor_email: str | None = None
    target_type: str
    target_id: str | None = None
    details: dict[str, Any]
    created_at: datetime


class SecurityAuditLogsPublic(SQLModel):
    data: list[SecurityAuditLogPublic]
    count: int


# ==========================================
# Client Relationships & KYC Evidence Models
# ==========================================


class ClientRelationshipBase(AuditMixin, SQLModel):
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    related_client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    relationship_role: PartyRelationshipRole = Field(index=True)
    notes: str | None = Field(default=None, max_length=500)


class ClientRelationship(ClientRelationshipBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )


class ClientRelationshipCreate(SQLModel):
    related_client_id: uuid.UUID
    relationship_role: PartyRelationshipRole
    notes: str | None = Field(default=None, max_length=500)


class ClientRelationshipPublic(ClientRelationshipBase):
    id: uuid.UUID
    created_by_id: uuid.UUID | None = None
    related_client_name: str | None = None
    related_client_type: str | None = None


class ClientRelationshipsPublic(SQLModel):
    data: list[ClientRelationshipPublic]
    count: int


class KycEvidenceItemBase(AuditMixin, SQLModel):
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    requirement_code: str = Field(index=True, max_length=64)
    label: str = Field(max_length=255)
    scope: str = Field(default="party", max_length=128)
    required_for_action: str = Field(default="placement", max_length=64)
    status: KycStatus = Field(default=KycStatus.MISSING, index=True)
    source: str | None = Field(default="manual", max_length=64)
    document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    verified_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )
    verified_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    expires_at: date | None = None
    rejection_reason: str | None = Field(default=None, max_length=500)
    followup_activity_id: uuid.UUID | None = Field(
        default=None, foreign_key="activity.id", index=True
    )


class KycEvidenceItem(KycEvidenceItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class KycEvidenceItemCreate(SQLModel):
    requirement_code: str = Field(max_length=64)
    label: str = Field(max_length=255)
    scope: str = Field(default="party", max_length=128)
    required_for_action: str = Field(default="placement", max_length=64)
    status: KycStatus = Field(default=KycStatus.MISSING)
    source: str | None = Field(default="manual", max_length=64)
    document_id: uuid.UUID | None = None
    expires_at: date | None = None


class KycEvidenceItemUpdate(SQLModel):
    status: KycStatus | None = None
    source: str | None = Field(default=None, max_length=64)
    document_id: uuid.UUID | None = None
    expires_at: date | None = None
    rejection_reason: str | None = Field(default=None, max_length=500)


class KycEvidenceItemPublic(KycEvidenceItemBase):
    id: uuid.UUID
    effective_status: KycStatus


class KycEvidenceItemsPublic(SQLModel):
    data: list[KycEvidenceItemPublic]
    count: int


class KycReadinessPublic(SQLModel):
    client_id: uuid.UUID
    action: str
    ready: bool
    blocking_items: list[KycEvidenceItemPublic]
    total_required: int


# ==========================================
# Authoritative Policy Term Models (ADR 0007)
# ==========================================


class PolicyTermBase(AuditMixin, SQLModel):
    policy_id: uuid.UUID = Field(foreign_key="policy.id", index=True)
    term_number: int = Field(default=1, ge=1)
    status: PolicyTermStatus = Field(default=PolicyTermStatus.CONFIRMED, index=True)
    coverage_start: date = Field(index=True)
    coverage_end: date = Field(index=True)
    sum_insured: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    net_premium: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    total_premium: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    agreed_cover: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    source_type: str = Field(default="placement", max_length=64)
    source_reference: str | None = Field(default=None, index=True, max_length=128)
    risk_note_id: uuid.UUID | None = Field(
        default=None, foreign_key="risknote.id", index=True
    )
    evidence_document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    confirmed_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    confirmed_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )
    cancelled_at: date | None = None
    cancellation_reason: str | None = Field(default=None, max_length=500)
    cancellation_authority: str | None = Field(default=None, max_length=255)
    cancellation_scope: str | None = Field(default=None, max_length=128)
    reinstated_from: date | None = None
    reinstatement_evidence_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    predecessor_term_id: uuid.UUID | None = Field(
        default=None, foreign_key="policyterm.id", index=True
    )


class PolicyTerm(PolicyTermBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class TermEndorsement(SQLModel, table=True):
    risk_note_id: uuid.UUID = Field(foreign_key="risknote.id", primary_key=True)
    term_id: uuid.UUID = Field(foreign_key="policyterm.id", index=True)
    effective_date: date
    recorded_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    cover: dict[str, Any] = Field(sa_column=Column(JSON, nullable=False))
    net_delta: Decimal = Field(sa_column=Column(Numeric(15, 2), nullable=False))
    total_delta: Decimal = Field(sa_column=Column(Numeric(15, 2), nullable=False))


class PolicyTermPublic(PolicyTermBase):
    id: uuid.UUID


class PolicyTermsPublic(SQLModel):
    data: list[PolicyTermPublic]
    count: int


# ==========================================
# Shared Operational Work Queue Models
# ==========================================


class WorkQueueItemBase(AuditMixin, SQLModel):
    category: WorkQueueCategory = Field(index=True)
    status: WorkQueueStatus = Field(default=WorkQueueStatus.OPEN, index=True)
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    policy_id: uuid.UUID | None = Field(
        default=None, foreign_key="policy.id", index=True
    )
    insurer_id: uuid.UUID | None = Field(
        default=None, foreign_key="insurer.id", index=True
    )
    product_id: uuid.UUID | None = Field(
        default=None, foreign_key="product.id", index=True
    )
    owner_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", index=True)
    next_action: str = Field(max_length=500)
    due_date: date = Field(index=True)
    source_entity_type: str | None = Field(default=None, max_length=64)
    source_entity_id: uuid.UUID | None = Field(default=None, index=True)
    reassignment_history: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON)
    )
    completed_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    completed_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )


class WorkQueueItem(WorkQueueItemBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class WorkQueueItemCreate(SQLModel):
    category: WorkQueueCategory
    client_id: uuid.UUID
    policy_id: uuid.UUID | None = None
    insurer_id: uuid.UUID | None = None
    product_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None
    next_action: str = Field(max_length=500)
    due_date: date
    source_entity_type: str | None = None
    source_entity_id: uuid.UUID | None = None


class WorkQueueItemUpdate(SQLModel):
    status: WorkQueueStatus | None = None
    owner_id: uuid.UUID | None = None
    next_action: str | None = Field(default=None, max_length=500)
    due_date: date | None = None
    reassignment_reason: str | None = Field(default=None, max_length=500)


class WorkQueueItemPublic(WorkQueueItemBase):
    id: uuid.UUID


class WorkQueueItemsPublic(SQLModel):
    data: list[WorkQueueItemPublic]
    count: int


# ==========================================
# Quotations & Placement Request Models
# ==========================================


class QuotationOpportunityBase(AuditMixin, SQLModel):
    opportunity_number: str = Field(unique=True, index=True, max_length=64)
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    owner_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", index=True)
    title: str = Field(max_length=255)
    status: QuotationStatus = Field(default=QuotationStatus.OPEN, index=True)
    accepted_revision_id: uuid.UUID | None = Field(default=None, index=True)


class QuotationOpportunity(QuotationOpportunityBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class QuotationOpportunityPublic(QuotationOpportunityBase):
    id: uuid.UUID


class QuotationOpportunitiesPublic(SQLModel):
    data: list[QuotationOpportunityPublic]
    count: int


class QuotationRevisionBase(AuditMixin, SQLModel):
    opportunity_id: uuid.UUID = Field(foreign_key="quotationopportunity.id", index=True)
    revision_number: int = Field(default=1, ge=1)
    source_type: QuotationSourceType = Field(index=True)
    insurer_id: uuid.UUID = Field(foreign_key="insurer.id", index=True)
    product_id: uuid.UUID = Field(foreign_key="product.id", index=True)
    external_reference: str | None = Field(default=None, max_length=128)
    evidence_document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    premium_calculation_id: uuid.UUID | None = Field(
        default=None, foreign_key="premiumcalculation.id", index=True
    )
    sum_insured: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    net_premium: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    taxes_total: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    total_premium: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    is_inclusive_external: bool = Field(default=False)
    valid_until: date | None = None
    terms_snapshot: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    override_reason: str | None = Field(default=None, max_length=500)
    superseded_by_revision_id: uuid.UUID | None = Field(default=None, index=True)
    is_accepted: bool = Field(default=False)
    accepted_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    accepted_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )


class QuotationRevision(QuotationRevisionBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class QuotationRevisionPublic(QuotationRevisionBase):
    id: uuid.UUID


class PlacementRequestBase(AuditMixin, SQLModel):
    internal_reference: str = Field(unique=True, index=True, max_length=64)
    entry_path: PlacementEntryPath = Field(index=True)
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    insurer_id: uuid.UUID = Field(foreign_key="insurer.id", index=True)
    product_id: uuid.UUID = Field(foreign_key="product.id", index=True)
    quotation_opportunity_id: uuid.UUID | None = Field(
        default=None, foreign_key="quotationopportunity.id", index=True
    )
    quotation_revision_id: uuid.UUID | None = Field(
        default=None, foreign_key="quotationrevision.id", index=True
    )
    status: PlacementStatus = Field(default=PlacementStatus.DRAFT, index=True)
    coverage_start: date
    coverage_end: date
    sum_insured: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    net_premium: Decimal | None = Field(
        default=None, sa_column=Column(Numeric(precision=15, scale=2), nullable=True)
    )
    total_premium: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    is_inclusive_external: bool = Field(default=False)
    agreed_cover: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    client_instruction_recorded_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    client_instruction_note: str | None = Field(default=None, max_length=500)
    submitted_to_carrier_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )
    carrier_confirmation_document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    carrier_policy_number: str | None = Field(default=None, max_length=128)
    confirmed_policy_id: uuid.UUID | None = Field(
        default=None, foreign_key="policy.id", index=True
    )
    confirmed_term_id: uuid.UUID | None = Field(
        default=None, foreign_key="policyterm.id", index=True
    )
    owner_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", index=True)


class PlacementRequest(PlacementRequestBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class PlacementRequestPublic(PlacementRequestBase):
    id: uuid.UUID


# ==========================================
# Phase 6: Direct Settlement & Commission Reconciliation
# ==========================================


class PremiumObligationBase(AuditMixin, SQLModel):
    endorsement_id: uuid.UUID | None = Field(
        default=None, foreign_key="termendorsement.risk_note_id"
    )
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    insurer_id: uuid.UUID = Field(foreign_key="insurer.id", index=True)
    policy_id: uuid.UUID | None = Field(
        default=None, foreign_key="policy.id", index=True
    )
    policy_term_id: uuid.UUID | None = Field(
        default=None, foreign_key="policyterm.id", index=True
    )
    payer_name: str | None = Field(default=None, max_length=255)
    transaction_type: str = Field(default="new_business", max_length=64)
    reference_number: str = Field(unique=True, index=True, max_length=64)
    authorized_debit_note_number: str | None = Field(default=None, max_length=64)
    issue_date: date = Field(index=True)
    due_date: date = Field(index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    currency: str = Field(default="KES", max_length=8)


class PremiumObligation(PremiumObligationBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class PremiumObligationPublic(PremiumObligationBase):
    id: uuid.UUID


class DirectSettlementReceiptBase(AuditMixin, SQLModel):
    client_id: uuid.UUID = Field(foreign_key="client.id", index=True)
    insurer_id: uuid.UUID = Field(foreign_key="insurer.id", index=True)
    payer_name: str | None = Field(default=None, max_length=255)
    recipient_type: str = Field(default="insurer", max_length=32)
    reference: str = Field(index=True, max_length=128)
    payment_date: date = Field(index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    currency: str = Field(default="KES", max_length=8)
    agency_cash_impact: Decimal = Field(
        default=Decimal("0.00"),
        sa_column=Column(Numeric(precision=15, scale=2)),
    )
    evidence_document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    verified_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )
    verified_at: datetime | None = Field(
        default=None,
        sa_column=Column(DateTime(timezone=True), nullable=True),
    )


class DirectSettlementReceipt(DirectSettlementReceiptBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class DirectSettlementReceiptPublic(DirectSettlementReceiptBase):
    id: uuid.UUID


class DirectSettlementAllocationBase(AuditMixin, SQLModel):
    receipt_id: uuid.UUID = Field(foreign_key="directsettlementreceipt.id", index=True)
    obligation_id: uuid.UUID = Field(foreign_key="premiumobligation.id", index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    allocation_date: date = Field(index=True)
    recorded_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )


class DirectSettlementAllocation(DirectSettlementAllocationBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class DirectSettlementAllocationPublic(DirectSettlementAllocationBase):
    id: uuid.UUID


class DirectSettlementReversalBase(SQLModel):
    receipt_id: uuid.UUID = Field(foreign_key="directsettlementreceipt.id", index=True)
    effective_date: date = Field(index=True)
    reason: str = Field(max_length=500)
    actor_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", index=True)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class DirectSettlementReversal(DirectSettlementReversalBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class DirectSettlementReversalPublic(DirectSettlementReversalBase):
    id: uuid.UUID


class PremiumAdjustmentBase(SQLModel):
    obligation_id: uuid.UUID = Field(foreign_key="premiumobligation.id", index=True)
    adjustment_type: str = Field(
        max_length=32
    )  # credit_note | endorsement_debit | external_refund
    document_number: str | None = Field(default=None, max_length=64)
    effective_date: date = Field(index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    reason: str = Field(max_length=500)
    actor_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", index=True)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class PremiumAdjustment(PremiumAdjustmentBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class PremiumAdjustmentPublic(PremiumAdjustmentBase):
    id: uuid.UUID


class InsurerCommissionConfirmation(SQLModel):
    document_id: uuid.UUID
    confirmed_on: date
    reference: str = Field(min_length=1, max_length=128)


class CommissionEntitlementBase(AuditMixin, SQLModel):
    endorsement_id: uuid.UUID | None = Field(
        default=None, foreign_key="termendorsement.risk_note_id"
    )
    confirmation_document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", unique=True
    )
    confirmation_reference: str | None = Field(default=None, max_length=128)
    confirmed_by_id: uuid.UUID | None = Field(default=None, foreign_key="user.id")
    confirmed_at: datetime | None = Field(
        default=None, sa_column=Column(DateTime(timezone=True))
    )

    insurer_id: uuid.UUID = Field(foreign_key="insurer.id", index=True)
    policy_id: uuid.UUID = Field(foreign_key="policy.id", index=True)
    policy_term_id: uuid.UUID = Field(foreign_key="policyterm.id", index=True)
    product_id: uuid.UUID | None = Field(
        default=None, foreign_key="product.id", index=True
    )
    calculation_base: str = Field(default="net_premium", max_length=64)
    rate_percent: Decimal = Field(sa_column=Column(Numeric(precision=7, scale=4)))
    earning_condition: str = Field(default="on_settlement", max_length=64)
    expected_amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    earned_amount: Decimal = Field(
        default=Decimal("0.00"),
        sa_column=Column(Numeric(precision=15, scale=2)),
    )
    withholding_tax: Decimal = Field(
        default=Decimal("0.00"),
        sa_column=Column(Numeric(precision=15, scale=2)),
    )
    other_deductions: Decimal = Field(
        default=Decimal("0.00"),
        sa_column=Column(Numeric(precision=15, scale=2)),
    )
    due_date: date = Field(index=True)
    earned_date: date | None = Field(default=None, index=True)
    source_settlement_id: uuid.UUID | None = Field(
        default=None, foreign_key="directsettlementreceipt.id", index=True
    )


class CommissionEntitlement(CommissionEntitlementBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class CommissionEntitlementPublic(CommissionEntitlementBase):
    id: uuid.UUID


class CommissionReceiptBase(AuditMixin, SQLModel):
    insurer_id: uuid.UUID = Field(foreign_key="insurer.id", index=True)
    reference: str = Field(index=True, max_length=128)
    receipt_date: date = Field(index=True)
    amount_received: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    statement_document_id: uuid.UUID | None = Field(
        default=None, foreign_key="document.id", index=True
    )
    recorded_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )


class CommissionReceipt(CommissionReceiptBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class CommissionReceiptPublic(CommissionReceiptBase):
    id: uuid.UUID


class CommissionAllocationBase(AuditMixin, SQLModel):
    receipt_id: uuid.UUID = Field(foreign_key="commissionreceipt.id", index=True)
    entitlement_id: uuid.UUID = Field(
        foreign_key="commissionentitlement.id", index=True
    )
    allocated_amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    allocation_date: date = Field(index=True)
    recorded_by_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id", index=True
    )


class CommissionAllocation(CommissionAllocationBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class CommissionAllocationPublic(CommissionAllocationBase):
    id: uuid.UUID


class CommissionAdjustmentBase(SQLModel):
    entitlement_id: uuid.UUID = Field(
        foreign_key="commissionentitlement.id", index=True
    )
    adjustment_type: str = Field(max_length=32)  # adjustment | reversal
    effective_date: date = Field(index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(precision=15, scale=2)))
    reason: str = Field(max_length=500)
    actor_id: uuid.UUID | None = Field(default=None, foreign_key="user.id", index=True)
    created_at: datetime = Field(
        default_factory=get_datetime_utc,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class CommissionAdjustment(CommissionAdjustmentBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


class CommissionAdjustmentPublic(CommissionAdjustmentBase):
    id: uuid.UUID


# ==========================================
# Late Binding / Rebuild
# ==========================================

InvoiceLineItemPublic.model_rebuild()
InvoicePublic.model_rebuild()
InvoicesPublic.model_rebuild()
PolicyPublic.model_rebuild()
PoliciesPublic.model_rebuild()
RiskNotePublic.model_rebuild()
RiskNotesPublic.model_rebuild()
ClaimPublic.model_rebuild()
ClaimsPublic.model_rebuild()
DocumentPublic.model_rebuild()
DocumentsPublic.model_rebuild()
VehiclePublic.model_rebuild()
VehiclesPublic.model_rebuild()
RenewalPublic.model_rebuild()
RenewalsPublic.model_rebuild()
ActivityPublic.model_rebuild()
ActivitiesPublic.model_rebuild()
PaymentRecordPublic.model_rebuild()
PaymentRecordsPublic.model_rebuild()
PaymentAllocationPublic.model_rebuild()
PaymentAllocationsPublic.model_rebuild()
RateTableVersionPublic.model_rebuild()
RateTableVersionsPublic.model_rebuild()
RateBracketPublic.model_rebuild()
RateBracketsPublic.model_rebuild()
RateBenefitPublic.model_rebuild()
RateBenefitsPublic.model_rebuild()
MedicalTierPublic.model_rebuild()
MedicalTiersPublic.model_rebuild()
TaxRateRulePublic.model_rebuild()
TaxRateRulesPublic.model_rebuild()
PremiumCalculationPublic.model_rebuild()
PremiumCalculationsPublic.model_rebuild()
InvitationPublic.model_rebuild()
InvitationsPublic.model_rebuild()
IPFAgreementPublic.model_rebuild()
IPFAgreementsPublic.model_rebuild()
CommissionSchedulePublic.model_rebuild()
CommissionSchedulesPublic.model_rebuild()
InvoiceBatchPublic.model_rebuild()
InvoiceBatchesPublic.model_rebuild()
DocumentJobPublic.model_rebuild()
DocumentJobsPublic.model_rebuild()
