# HealthWatch MS

An insurance agency management workspace for Kenyan retail and SME portfolios, tracking client KYC, policy containers, deterministic premium calculations, renewal workflows, document generation, and bounded receivable/payment ledgers.

## Language

### Parties & Portfolio

**Agency**:
An independent agent or agency business managing an authorised portfolio in one installation.
_Avoid_: Insurer, carrier, underwriter, brokerage consortium

**Agent / Account Manager**:
An authorised person carrying out placement, renewal, servicing or claims follow-up.
_Avoid_: Broker, sub-agent, freelance producer

**Client**:
The primary individual or organisational business relationship. Policyholder, insured, payer, contact and interested parties can be different.
_Avoid_: Customer, buyer, account

**Portfolio**:
The complete collection of active and historical policies, assets, documents, and financial records belonging to a client.
_Avoid_: Account summary

**Insurer**:
A licensed insurance carrier (underwriter) that assumes 100% of the underwriting risk for a policy.
_Avoid_: Agency, vendor, provider

**Product**:
A carrier offering with explicit administration, documentation and rating capabilities. An executable rate schedule is optional.
_Avoid_: Plan, policy

### Contracts, Rating & Lifecycle

**Policy**:
A continuing contract with one carrier under a stable internal identity. Preserve carrier number history. A carrier switch creates a linked successor.
_Avoid_: Risk note, cover slip, quote

**PolicyTerm**:
One confirmed period of insurance with inclusive dates, cover, pricing and evidence. May have endorsements. Independent of whether a Risk Note is required.

**Placement**:
The client's instruction to arrange cover and the agency's request to the insurer. Capture external agreements without requiring quotation history.

**Quotation**:
Versioned terms offered for a specific risk, based on a carrier offer or authorised calculation.

**Vehicle**:
A motor asset attached to a Policy, capturing registration number, make, model, year, insured value, and certified valuation metadata.
_Avoid_: Risk item

**Acquisition Form**:
The new-business intake record capturing client KYC, preliminary asset values, and operational placement instructions to the Insurer (such as requesting a temporary cover note pending valuation).
_Avoid_: Quote request

**RateTableVersion**:
An immutable, versioned schedule of pricing brackets, minimum premiums, benefit limits, and levy rules for a Product (`draft`, `published`, `retired`).
_Avoid_: Pricing config

**PremiumCalculation**:
A persisted, deterministic calculation run that evaluates an input snapshot against a published `RateTableVersion` (or an audited `carrier_quoted` override backed by a carrier quote `Document` and reason) and `StatutoryLevy` rules to produce itemized, fixed-point `Decimal` KES totals; the sole calculation authority in the system.
_Avoid_: Estimate, draft quote

**StatutoryLevy**:
An applicable charge with a documented basis, effective dates, exemptions and rounding. Demo amounts are examples.
_Avoid_: Tax estimate, fee

**Renewal**:
An agent-initiated case for a successor term with reviewed insurer evidence, revisions, client instructions and carrier outcome. At most one open case per policy.
_Avoid_: Endorsement, policy extension

**Invitation**:
A client-facing renewal offer based on a reviewed revision of insurer terms. Preserve what was sent.
_Avoid_: Carrier renewal notice, invoice

**Endorsement**:
A mid-term modification to an active Policy's coverage or insured assets (such as adding a vehicle or adjusting sum insured after valuation) that produces a delta calculation.
_Avoid_: Renewal

**RiskNote**:
An immutable transaction overview slip (`cover_snapshot`) prepared for the carrier on slip-based lines (Motor, Domestic) for new business, renewals, or endorsements; never generated for Medical policies or cancellations.
_Avoid_: Policy, invoice, receipt

**SpecialConditions**:
Editable markdown clauses attached to a `RiskNote` and included in its `RenderedDocument`.

### Financial Ledger & Evidence

**Invoice**:
A formal billing debit issued to a Client for agreed coverage, settled through `PaymentAllocation` records.
_Avoid_: Risk note, bill

**InvoiceBatch**:
A monthly consolidation grouping all Invoices issued to a Client within a calendar month.
_Avoid_: Statement

**PaymentRecord**:
A verified payment with an identified recipient and reference. Only agency receipts increase agency cash. Direct carrier settlements require independent matching.
_Avoid_: Proof of payment, insurer receipt, client receipt

**PaymentAllocation**:
The append-only application of a specific amount from a `PaymentRecord` against an outstanding `Invoice` under lock.
_Avoid_: Payment, receipt

**Proof of Payment**:
Unverified client-submitted payment evidence (such as an M-Pesa message screenshot, bank transfer slip, or IPF form) stored as a `Document` without altering `Invoice` balances.
_Avoid_: Payment record, insurer receipt

**Insurer Receipt**:
Evidence of premium received by the insurer for a specific transaction. Record coverage confirmation separately where the receipt does not establish it.
_Avoid_: Payment record, proof of payment, client receipt

**Statement**:
An on-demand chronological account summary generated from a Client's issued Invoices and net active PaymentAllocations, displaying running balances and unapplied funds.
_Avoid_: Invoice batch, ledger export

**IPFAgreement**:
A documented financing arrangement recording facility, deposit, commitment and disbursement. A commitment is not cash.
_Avoid_: Installment plan

**CommissionSchedule**:
Effective-dated rules for commission and withholding by recipient, insurer and product. Separate expected, earned and paid commission.
_Avoid_: Broker fee

### Documents, Claims & Operations

**DocumentJob**:
An asynchronous background task that tracks generating and storing a PDF for a domain record (`RiskNote`, `Invoice`, `Statement`, or `PolicySchedule`) from a request-time snapshot.
_Avoid_: Sync export

**RenderedDocument**:
The immutable HTML or PDF output produced from a domain record and its frozen input snapshot.
_Avoid_: Template

**Claim**:
An advocacy case tied to the insured risk and term at loss. Track evidence, follow-up and outcome. Product-specific milestones are optional.
_Avoid_: Incident ticket

**Activity**:
An append-only chronological log entry (call, email, meeting, reminder, or note) attached to a Client, Policy, Renewal, or Claim that never triggers workflow state transitions.
_Avoid_: Correspondence, audit trigger, claim event
