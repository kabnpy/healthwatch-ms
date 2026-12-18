# HealthWatch MS v1 — Kenyan insurance agency operations

**Frozen scope · baseline 2641bd2.** This specification defines required behaviour. Use the [release checks](release_checks.md) for acceptance and the [implementation plan](implementation_plan.md) for delivery order. [ADR 0007](adr/0007-agency-workflows.md) resolves earlier design conflicts. Older examples, existing features and demo prices do not set release obligations. Send new discoveries to the backlog unless a correctness, security or usability defect blocks an agreed workflow.

## 1. Purpose and boundaries

Deliver a production-quality, self-hostable portfolio project for independent Kenyan agents and small agencies. Staff manage enquiries, new business, servicing, renewals, claims, premiums and commission reconciliation. Financial tracking is limited to agency operations. HealthWatch is one acceptance case. Another agency must be able to configure and use the same build without source edits.

Use one agency per installation, KES, Nairobi business dates, UTC audit timestamps and one insurer per contract. Start empty, with a separate optional synthetic demonstration dataset. Administrators configure identity, branding, contacts, document numbering, reminder periods (initially 30 days), staff permissions, insurers, products and rating schedules. Support both a solo operator with combined permissions and teams with separated duties. Attribute each action to its operator.

## 2. Daily work, clients and evidence

- The shared work queue covers expiring policies, overdue renewals, undecided quotations, unconfirmed placements, missing documents, payment verification, outstanding premiums, claims and general follow-ups. Reminders appear in the workspace. Each open item has a client, owner, next action and due date. Default owner to the creating agent. Allow reassignment without losing the timeline. Filter by agent, insurer, product and period. Completing a task never establishes cover.
- Search authorised records by client name, phone, PIN, policy number and registration. Show portfolio history, documents, activities and balances for individual and corporate clients. Record company contacts and basic relationships. Validate imports, preview errors and match stable source references on retries. Reference individuals and organisations separately as policyholder, insured, dependant, member, payer, contact or interested party. Record relationships without inherited visibility, pooled balances or consolidated billing. Flag possible duplicates for human review.
- Enquiry intake may start with only a necessary contact or reference and purpose. Obtain required privacy information and authority before collecting personal data. Distinguish missing, collected, verified, expired and rejected evidence. Store verifier, time, scope, source and expiry where relevant. Determine required checks by party, insurer, product and action. Prevent an action when its mandatory checks are incomplete. An import cannot imply verification. See the compliance checks before live use.
- Restrict administrative configuration to administrators, placement and servicing to authorised agents, and settlement, reversals and commission reconciliation to finance-authorised staff. Limit sensitive KYC and medical access separately. Apply permissions to API, attachments, exports, search and print. Disable departed users without erasing attribution. Audit access to sensitive files and changes to authority. Preserve append-only activity and decision histories. Establish retention, legal holds, disposal, incident response and tested backup restoration before live use.

## 3. Placement and quoting

Accept three entry paths. Direct placement needs instructions and agreed terms without a prior quotation record. Carrier offers preserve the original document, reference, premium, validity and decision. Schedule quotes follow published rates within delegated authority. Generate branded quotations and retain original external offers. Identify the source on every version. Compare competing offers. Keep immutable revisions and negotiation history. Capture client acceptance against one version, invalidate it after material changes and carry the accepted terms into placement without retyping. Expired offers require reconfirmation. No need to recreate carrier PDFs, normalise every exclusion or send messages automatically.

Separate the client's instructions from the agency's placement request and the insurer's confirmation. A takeover records the existing contract, dates, evidence and opening items without issuing a second invoice or Risk Note. Flag missing documents for follow-up. Use internal references before a carrier number is available. A draft or unconfirmed placement cannot appear as active.

### Product capabilities

| Scope | Required information and behaviour |
| --- | --- |
| General products and individual/family medical | Register and service policies, renew where applicable, attach externally agreed terms, track claims and reconcile money even without a local calculator. Display available actions per product. |
| Motor | Vehicles, usage, valuation date and validity, agreed values, riders, excesses and certificates. Support comprehensive brackets and minimums, and fixed third-party tariffs independent of value. A fleet size in a sample is no limit. |
| Domestic | Insured location, component values, limits and selected extensions. Accept an externally supplied premium without requiring a domestic calculator. |
| Individual and family medical | Principal, dependants, plan, benefits and limits per term. Accept insurer pricing. Restrict medical records. No Risk Note. |

Only motor comprehensive and third-party rating are required calculators. Retain other useful rating capabilities without requiring wider coverage.

Use immutable, effective-dated schedules and persisted PremiumCalculation results for calculated amounts. Keep exact decimal inputs, source, rate version, components, tax basis, rounding (half up to cents) and total. Reject gaps and ambiguous brackets. A carrier quote can be recorded without a rate table. Preserve inclusive totals, distinguish unknown components from zero and never add levies twice. Require evidence and reason for a negotiated override. Compare revisions on like bases. Block unreconciled itemised issuance. No sample levy, deposit percentage, cap or tax rate is a universal default.

## 4. Policies, terms and changes

Register each policy under a stable internal identity. A policy continues with the same carrier where continuity is confirmed. Keep identifiers and their history. A carrier switch opens a linked successor policy. The confirmed PolicyTerm is the coverage authority. Each term records inclusive start and end dates, insured parties, assets, agreed cover, price, evidence and confirmation. Default to one calendar year, allow any valid duration including one day. Document validity never determines term duration. Do not infer a term from an anniversary. Preserve unknown dates and display a task to resolve them.

Select the confirmed term effective on the requested date, applying changes effective by that date. Show future cover separately. Flag gaps and overlapping terms for resolution. An immutable Risk Note summarises instructions for slip-based products. It is never the sole record of coverage. Medical and cancellations never produce one.

An endorsement records requested and confirmed changes, effective date within the term, old and new terms and any additional premium or return premium. Use insurer-confirmed amounts or an approved calculation. Record the difference and issue the appropriate document only where authorised. Cancellation requires scope, reason, authority and effective date. Preserve the prior period and record any externally confirmed refund separately without moving funds. Reinstatement requires explicit evidence and preserves any gap. Losing a renewal cannot cancel existing cover.

## 5. Renewals

Agents initiate renewals manually. Show 0–30, 31–60, 61–90 day and overdue queues. A product supplies the renewable default, overridable per policy. Keep all expiries visible, suppress routine renewal tasks for non-renewable business. Staff may start early. A reminder never creates a transaction. Enforce one open renewal per policy under concurrency. Reject stale writes with HTTP 409. A shortcut must record the same evidence as its individual steps.

| Milestone | Required behaviour |
| --- | --- |
| Start | Identify expiring term, proposed dates and owner. Request insurer terms before relying on any prior arrangement, including fixed tariffs. |
| Receive | Attach original notice by default. An alternative insurer-issued document requires a reason, source, actor and timestamp. A phone note alone cannot replace the original evidence. |
| Review | Manually capture proposed terms. Compare against the expiring term and prior Risk Note where applicable. Show premiums, values, dates, rates, levies, benefits, limits and excesses when available. Mark omissions unknown. Require explicit agent review even with no differences. |
| Negotiate | Keep the original proposal. Append each revision with reason, changed terms, insurer contact, channel, date, author and supporting reference. Record a phone agreement following a notice or attach the email. Honour documented continuing concessions within their scope. Resolve discrepancies before invitation. |
| Invite | Prepare an invitation from the reviewed revision. Record actual communication separately. Preserve sent versions. A change reopens review and invalidates prior acceptance. |
| Proceed | Record client instructions against that revision. Verify settlement separately. Allow independent entry of evidence, client instructions, settlement and carrier response in arrival order. Enforce prerequisites on the action they authorise. A call, guarantee or screenshot cannot create cleared money. |
| Complete | Require applicable payment checks and insurer evidence confirming dates and cover. Create the successor term once, issue appropriate slip and billing records only when required, retain history and close tasks. A future start remains scheduled. |
| Close without renewal | Record lapse, loss, client decision or remarketing, date, actor and reason. Link any successor. Stop routine reminders. |

Complete the manual journey without extraction or outbound automation.

## 6. Premium and commission tracking

### Direct insurer settlement

Use fixed-point decimal amounts and round half up to cents throughout premium and commission tracking. Record the client premium obligation, creditor, payer, due date, amount and transaction. Link the confirmed term when available. The client pays the insurer directly. Issue an invoice or debit note only where authorised. Keep the obligation trackable without inventing an agency invoice. Proof awaiting verification changes no balance. Finance verifies the recipient, amount, date, currency, reference and supporting documents before recording a direct settlement confirmation. This never increases agency cash or establishes cover by itself.

Match partial or multiple payments, including one payment across eligible obligations. Keep unmatched payments and prepayments visible by recipient until allocated. Never issue a second demand for settled amounts. Prevent duplicates, cross-client and wrong-recipient matches. Lock payment and obligation during allocation. Bound allocations by both remaining amounts. Show overdue balances. Preserve originals and post corrections, reversals and credits as dated entries with actor and reason. Reconstruct client statements, unapplied amounts and ageing at the requested cutoff.

### Commission reconciliation

Configure effective-dated rates, calculation bases and earning conditions by insurer and product. Preserve the arrangement applied to each term and transaction. Track expected commission separately from earned amounts. A prior term's receipt cannot earn a new entitlement. Record actual deductions and withholding separately from money received. Keep dated adjustments, reversals and their reasons.

Finance records an insurer payment once, attaches its statement and manually allocates it across eligible entitlements, including partial receipts. Prevent duplicate submission, cross-insurer matching and over-allocation under concurrent edits. Reconcile receipt totals to allocations plus unmatched funds. Reconcile earned amounts after adjustments and reversals to net receipts, documented deductions, withholding and outstanding differences, counting each entry once. Track discrepancies, their resolution and outstanding ageing by due date. Reconcile monthly by insurer. Keep commission receipts separate from client premium settlement.

## 7. Claims, documents and reporting

**Claims.** Provide a lightweight register with intake date, claim and carrier references, incident date and details, claimant, affected asset or member, term at loss, supporting evidence, status, owner, next action, follow-up date, settlement information and closure outcome. Record the insurer's decision and surface authorised history during renewal. Allow closure without repair or settlement where appropriate.

**Issued documents.** Generate branded quotations, renewal invitations, applicable Risk Notes, authorised premium invoices or debit notes, credit notes, client statements and direct settlement confirmations. Apply agency branding and appropriate numbering, preview before issue, and provide printable A4 and PDF output. Preserve issued versions and source snapshots across configuration changes. Retrying a job cannot duplicate issuance. Keep sensitive records out of public URLs, logs and samples.

**Standard reports.** Each supports appropriate date, insurer, product, owner and status filters, permission-aware CSV export and printable views. Use stable references to trace rows to source records. Financial results must be reproducible at historical cutoffs.

| ID | Report | Required result |
| --- | --- | --- |
| T1 | Business production | Confirmed new and renewal transactions and premium movements, excluding unconfirmed requests and duplicate takeovers |
| T2 | Policy register | Clients, carriers, policy numbers, insured subjects, sums or limits, dates, status and premiums paid |
| T3 | Premium outstanding and ageing | Open and overdue obligations by client, recipient and due date |
| T4 | Payment register | References, recipients, proof status, verified, allocated, unmatched and reversed amounts |
| T5 | Commission register and reconciliation | Monthly insurer totals, term entitlements, receipts, deductions, adjustments, ageing and differences |
| T6 | Renewal performance | Eligible expiries, in-progress, renewed and lost cases with reasons |
| T7 | Quotation conversion | Enquiries with offers, decisions and placements, counting revisions once and excluding direct placements |
| T8 | Claims register | Loss, relevant term, owner, follow-up, status, settlement and outcome |

**Release quality.** Require authenticated access, audit history, consistent staff navigation, readable forms, useful empty and error states, safe migrations, automated regression tests, backup and restoration, and operator instructions for installation, upgrades and recovery. A technical portfolio release uses synthetic data. Live use requires the separate checks below.

## 8. Live deployment

The following are conservative product choices pending verification for a specific agency. These checks apply before using real records. They do not require an agent to supply personal documents for an anonymous estimate.

- Verify licence, appointment and current identity requirements per product. The [FRC sector list](https://www.frc.go.ke/compliance/sectors/insurance/) alone does not establish a universal KYC deadline for general insurance agents. Capture the lawful basis, purpose and customer notice for personal data. Verify authority, required documents and exceptions before submitting for binding. Produce a register of client, policy number, insured subject, sum insured, premiums paid and inception and renewal dates for the Kenyan office under [Insurance Act §197](https://ira.go.ke/assets/file/insurance-act-updated-2023.pdf#page=103).
- Route sensitive declarations directly to the insurer until the agency establishes an applicable [Data Protection Act §46](https://www.odpc.go.ke/wp-content/uploads/2024/02/TheDataProtectionAct__No24of2019.pdf) basis and [health data controls](https://www.odpc.go.ke/wp-content/uploads/2024/02/ODPC-Guidance-Note-on-Processing-of-Health-Data.pdf). Review guardian authority, registration, risk assessment, breach procedures, retention and hosting before enabling those records.
- Confirm current premium handling rules with qualified Kenyan counsel and obtain each carrier mandate. The [IRA consolidation at §156](https://ira.go.ke/assets/file/insurance-act-updated-2023.pdf#page=88) prints text affected by the [2021 judgment](https://kenyalaw.org/articles/2021-02-04/kenyalawblog/kenya-law-weekly-issue-122021). Later legal effect remains unresolved here. Verify current [commission ceilings](https://www.ira.go.ke/assets/file/insurance-regulations-updated-2023.pdf), agreed rates and [recipient-specific withholding](https://www.zd.kra.go.ke/images/publications/Income-Tax-Act-2026.pdf#page=113) separately.

The renewal queue draws on [Wakala360's expiry workflow](https://wakala360.co.ke/renewal-tracking), offer comparison and direct settlement on [NaliSuite](https://hostnali.co.ke/nalisuite/apps/insurance-agency-brokerage/), and the product checks on [Britam motor](https://ke.britam.com/buy/motor) and [Jubilee family benefits](https://jubileeinsurance.com/ke/blog/jubilee-health-insurance-costs-plans-pricing-how-to-choose-the-best-one/). These are examples of supported journeys. Agency-specific approval powers, tariffs and documents must come from the agency's appointments.

## 9. Scope exclusions

Complete the manual release first. Insurer PDF extraction is the first post-release enhancement. Retain manual fallback and explicit review. Defer OCR, bulk document ingestion, external AI, automated commission statement ingestion, outbound reminders, automated email and WhatsApp, client portals, public website integration and online quoting.

Defer financing and IPF, agency premium collection and cash receipts, insurer remittance, consolidated monthly billing, payment processing, gateways, carrier APIs and accounting integrations. Defer new calculators, advanced medical membership servicing, group schemes, complex corporate relationships, a general compliance rules engine, specialised repairs, adjuster administration, discharge workflows, advanced commission arrangements, producer splits, subagent payouts, automated tax expansion, custom reports and advanced analytics.

General ledgers, journals, payroll, expenses, bank reconciliation, tax returns, financial statements, insurer adjudication, life and investment administration are outside the core. Keep distribution compatible with open-source and commercial installations. Defer shared multi-tenancy, subscription and licensing infrastructure. Leave pricing, licensing and hosting decisions open.

Existing deferred features may remain isolated or disabled. Their presence requires neither removal nor release acceptance.
