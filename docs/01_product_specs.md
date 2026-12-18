# Kenyan insurance agency workspace

Release requirements · 18 December 2026 · [Vocabulary](../GLOSSARY.md) · [Acceptance and delivery](release_checks.md)

This document defines the intended release. It is not a statement of implemented features or legal approval. The earlier HealthWatch draft (commit `efb8118`) preserves the original scenarios and local edits. Where they conflict, this baseline and [ADR 0007](adr/0007-agency-workflows.md) take precedence. Insurer examples and demo prices have no production authority.

## 1. Purpose and boundaries

A solo agent or small Kenyan agency can find a client's portfolio, establish what evidence supports cover on a specified date, identify outstanding work and reconcile who paid whom. Staff can record legitimate work performed by phone, email or an insurer portal without inventing missing history. A recorded instruction, a payment and insurer confirmation answer separate questions.

Use one agency per installation, KES, Nairobi business dates, UTC event timestamps and one insurer per contract. Support a clean installation without sample records. Configure identity, contacts, document numbering, staff, reminder lead time (30 days initially), carriers and enabled products. A solo user may perform multiple authorised duties. Record who performed each action even in solo mode.

Keep the core staff-only. Defer public website integration, client portal, lead campaigns, outbound automation, shared hosting, producer splits, coinsurance, full accounting, payment processing, life and investments. Maintain compatibility with self-hosting and commercial installations without choosing licensing or hosting terms here.

## 2. Daily work, clients and evidence

- The home queue answers what is due, overdue, waiting on another party or at risk of expiry. Each open item has a client, owner, next action and due date. Default owner to the creating agent. Allow reassignment without losing the timeline. Filter by agent, insurer, product and period. Completing a task never establishes cover.
- Search authorised records by client name, phone, PIN, policy number and registration. A client is the primary business relationship. Reference individuals and organisations separately as policyholder, insured, member, payer, contact or interested party. Record relationships without inherited visibility, pooled balances or consolidated billing. Flag possible duplicates for human review.
- Intake may start with only a necessary contact or reference and purpose. Obtain required privacy information and authority before collecting personal data. Distinguish missing, collected, verified, expired and rejected evidence. Store verifier, time, scope, source and expiry where relevant. Determine required checks by party, insurer, product and action. Prevent an action when its mandatory checks are incomplete. An import cannot imply verification. See the compliance checks before live use.
- Restrict administrative configuration to administrators, placement and servicing to authorised agents, and settlement, reversals and commission reconciliation to finance-authorised staff. Limit sensitive KYC and medical access separately. Apply permissions to API, attachments, exports, search and print. Disable departed users without erasing attribution. Audit access to sensitive files and changes to authority. Establish retention, legal holds, disposal, incident response and tested backup restoration before live use.

## 3. Placement and quoting

Accept three entry paths. Direct placement needs instructions and agreed terms without a prior quotation record. Carrier offers preserve the original document, reference, premium, validity and decision. Schedule quotes follow published rates within delegated authority and can produce a branded quote. Identify the source on every version. Allow multiple offers and negotiated revisions, mark superseded offers and carry the accepted revision into placement without retyping. Expired offers require reconfirmation. No need to recreate carrier PDFs, normalise every exclusion or send messages automatically.

Separate the client's instructions from the agency's placement request and the insurer's confirmation. A takeover records the existing contract, dates, evidence and opening items without issuing a second invoice or Risk Note. Flag missing documents for follow-up. Use internal references before a carrier number is available. A draft or unconfirmed placement cannot appear as active.

### Product capabilities

| Scope | Required information and behaviour |
| --- | --- |
| All general and medical products | Register, serve, renew where applicable, attach externally agreed terms, track claims and reconcile money even without a local calculator. Display available actions per product. |
| Motor | Vehicles, usage, valuation date and validity, agreed values, riders, excesses and certificates. Support comprehensive brackets and minimums, and fixed third-party tariffs independent of value. A fleet size in a sample is no limit. |
| Domestic | Insured location, component values, limits and selected extensions. Price components separately using approved schedules and preserve totals. |
| Individual and family medical | Principal, dependants, membership changes, plan, benefits and limits per term. Accept insurer pricing. Restrict medical records. No Risk Note. |

Use immutable, effective-dated schedules and persisted PremiumCalculation results for calculated amounts. Keep exact decimal inputs, source, rate version, components, tax basis, rounding (half up to cents) and total. Reject gaps and ambiguous brackets. A carrier quote can be recorded without a rate table. Preserve inclusive totals, distinguish unknown components from zero and never add levies twice. Require evidence and reason for a negotiated override. Compare revisions on like bases. Block unreconciled itemised issuance. No sample levy, deposit percentage, cap or tax rate is a universal default.

## 4. Policies, terms and changes

A policy continues with the same carrier where continuity is confirmed. Keep identifiers and their history. A carrier switch opens a linked successor policy. Each term records inclusive start and end dates, insured parties, assets, agreed cover, price, evidence and confirmation. Default to one calendar year, allow any valid duration including one day. Document validity never determines term duration. Do not infer a term from an anniversary. Preserve unknown dates and display a task to resolve them.

Select the confirmed term effective on the requested date, applying changes effective by that date. Show future cover separately. Flag gaps and overlapping terms for resolution. A Risk Note summarises instructions for slip-based products. It is never the sole record of coverage. Medical and cancellations never produce one.

An endorsement records requested and confirmed changes, effective date within the term, old and new terms and any additional premium or return premium. Use insurer-confirmed amounts or an approved calculation. Issue a debit or credit when needed. Cancellation requires scope, reason, authority and effective date. Preserve the prior period and record refunds separately. Reinstatement requires explicit evidence and preserves any gap. Losing a renewal cannot cancel existing cover.

## 5. Renewals

Show 0–30, 31–60, 61–90 day and overdue queues. A product supplies the renewable default, overridable per policy. Keep all expiries visible, suppress routine renewal tasks for non-renewable business. Staff may start early. A reminder never creates a transaction. Enforce one open renewal per policy under concurrency. Reject stale writes with HTTP 409. A shortcut must record the same evidence as its individual steps.

| Milestone | Required behaviour |
| --- | --- |
| Start | Identify expiring term, proposed dates and owner. Request insurer terms before relying on any prior arrangement, including fixed tariffs. |
| Receive | Attach original notice by default. An alternative insurer-issued document requires a reason, source, actor and timestamp. A phone note alone cannot replace the original evidence. |
| Review | Manually capture proposed terms. Compare against the expiring term and prior Risk Note where applicable. Show premiums, values, dates, rates, levies, benefits, limits and excesses when available. Mark omissions unknown. Require explicit agent review even with no differences. |
| Negotiate | Keep the original proposal. Append each revision with reason, changed terms, insurer contact, channel, date, author and supporting reference. Record a phone agreement following a notice or attach the email. Honour documented continuing concessions within their scope. Resolve discrepancies before invitation. |
| Invite | Prepare an invitation from the reviewed revision. Record actual communication separately. Preserve sent versions. A change reopens review and invalidates prior acceptance. |
| Proceed | Record client instructions against that revision. Verify settlement separately. Record outstanding evidence and carrier response in the order received. A call, guarantee or screenshot cannot create cleared money. |
| Complete | Require applicable payment checks and insurer evidence confirming dates and cover. Create the successor term once, issue appropriate slip and billing records only when required, retain history and close tasks. A future start remains scheduled. |
| Close without renewal | Record lapse, loss, client decision or remarketing, date, actor and reason. Link any successor. Stop routine reminders. |

Support the manual path first. The first post-release enhancement is selectable-text PDF extraction by insurer, product and template version. Preserve originals, offer uncertain matches for review and allow manual fallback. Extraction never approves a renewal. Defer OCR, bulk ingestion and external AI.

## 6. Settlement and commissions

Track the debtor, creditor, recipient, transaction and evidence separately. Prefer documented direct insurer settlement. Do not enable agency collection, net remittance or financing exceptions solely because a configuration switch exists. Require verified authority for each supported arrangement.

- A proof upload alone affects no balances. Confirm recipient, amount, date, currency, reference and transaction before matching. A carrier receipt can support multiple facts only where explicitly evidenced. No cross-client or duplicate credit.
- A direct insurer settlement reduces the matching obligation without increasing agency cash. Keep a confirmed prepayment unmatched until the debit exists. Show unapplied amounts separately by recipient. Never issue a second demand for a settled amount.
- Lock payment and invoice during allocation. Bound allocations by both remaining amounts. Partial and multiple payments are valid. Post corrections as dated reversals or credits with actor and reason. Reconstruct statements at cutoff from dated events including reversals. Monthly batches group invoices without duplicating debits.
- Record IPF facility, deposit, commitment and disbursement separately. A guarantee is evidence, never cleared cash. No automatic cover or hard-coded deposit percentage.
- Maintain effective-dated commission and withholding rules by insurer, product, recipient and authority. Separate expected, earned, received and reversed amounts. Match commission evidence to the correct term. Export balances and differences by carrier and month. Do not use a past receipt to establish present cover.

## 7. Claims and records

Track the affected term at loss date, claimant, asset or member, insurer reference, evidence, owner and next follow-up. Start at reported, track open work, close with reason and outcome. Adjusters, repairs and discharge vouchers are optional milestones. Record carrier decisions and outcomes without implying agency underwriting authority. Surface relevant claims during renewal. Defer loss ratios until the numerator, denominator and period are defined.

Preserve issued versions and originating inputs for invitations, slips, invoices and statements. Preview before issue. Retry failed jobs without duplicate issue. Keep confidential records out of public URLs, logs and sample data. Export portfolios and ledger entries with stable references. Run the [release checks](release_checks.md) before calling the project complete.

## 8. Live deployment

The following are conservative product choices pending verification for a specific agency. These checks apply before using real records. They do not require an agent to supply personal documents for an anonymous estimate.

- Verify licence, appointment and current identity requirements per product. The [FRC sector list](https://www.frc.go.ke/compliance/sectors/insurance/) alone does not establish a universal KYC deadline for general insurance agents. Capture the lawful basis, purpose and customer notice for personal data. Verify authority, required documents and exceptions before submitting for binding. Produce a register of client, policy number, insured subject, sum insured, premiums paid and inception and renewal dates for the Kenyan office under [Insurance Act §197](https://ira.go.ke/assets/file/insurance-act-updated-2023.pdf#page=103).
- Route sensitive declarations directly to the insurer until the agency establishes an applicable [Data Protection Act §46](https://www.odpc.go.ke/wp-content/uploads/2024/02/TheDataProtectionAct__No24of2019.pdf) basis and [health data controls](https://www.odpc.go.ke/wp-content/uploads/2024/02/ODPC-Guidance-Note-on-Processing-of-Health-Data.pdf). Review guardian authority, registration, risk assessment, breach procedures, retention and hosting before enabling those records.
- Confirm current premium handling rules with qualified Kenyan counsel and obtain each carrier mandate. The [IRA consolidation at §156](https://ira.go.ke/assets/file/insurance-act-updated-2023.pdf#page=88) prints text affected by the [2021 judgment](https://kenyalaw.org/articles/2021-02-04/kenyalawblog/kenya-law-weekly-issue-122021). Later legal effect remains unresolved here. Verify current [commission ceilings](https://www.ira.go.ke/assets/file/insurance-regulations-updated-2023.pdf), agreed rates and [recipient-specific withholding](https://www.zd.kra.go.ke/images/publications/Income-Tax-Act-2026.pdf#page=113) separately. Check lender agreements rather than extrapolating from one [IPF product](https://insurance.co-opbank.co.ke/insurance-premium-finance-ipf/).

The renewal queue draws on [Wakala360's expiry workflow](https://wakala360.co.ke/renewal-tracking), offer comparison and direct settlement on [NaliSuite](https://hostnali.co.ke/nalisuite/apps/insurance-agency-brokerage/), and the product checks on [Britam motor](https://ke.britam.com/buy/motor) and [Jubilee family benefits](https://jubileeinsurance.com/ke/blog/jubilee-health-insurance-costs-plans-pricing-how-to-choose-the-best-one/). These are examples of supported journeys. Agency-specific approval powers, tariffs and documents must come from the agency's appointments.
