# Agency workspace implementation plan

**Start with Phase 1.** Deliver a working manual application for one Kenyan agency per installation. The first useful demonstration is a genuine takeover and expiry queue. The release candidate must also handle new business, renewals, money, claims and recovery. Use synthetic records throughout development.

The [product specification](01_product_specs.md) defines the behaviour. The [release checklist](release_checks.md) supplies the R1–R9 acceptance scenarios. [ADR 0007](adr/0007-agency-workflows.md) resolves earlier design conflicts. This plan sets build order and completion criteria. No phase is signed off by this document.

## Priorities and dependencies

| Phase | Priority | Deliverable | Requires | Checks closed |
| --- | --- | --- | --- | --- |
| 1 | P0 | A clean installation and controlled staff access | Existing test isolation | R1 |
| 2 | P0 | Client intake, relationships and KYC controls | 1 | R2 |
| 3 | P0 | Confirmed terms and safe portfolio migration | 2 | R4 coverage cases, pending financial checks |
| 4 | P1 | Expiry desk and assigned renewal work | 3 | R5 |
| 5 | P1 | Direct placement and optional quotations | 3 | R3 |
| 6 | P0 | Settlement, corrections and commissions | 3 | R7 and remaining R4 checks |
| 7 | P1 | Complete manual renewal and claim servicing | 4, 5, 6 | R6, R8 |
| 8 | Release gate | Reproducible installation, recovery and release evidence | 1–7 | R9 and regression of R1–R8 |

P0 protects access, coverage and money. P1 completes the staff workflows. **Both are required for release.** For a single developer, work in table order to demonstrate portfolio management early. After Phase 3, phases 4–6 can proceed independently. Prioritise Phase 6 if capacity is constrained by financial risk. Keep one shared definition of a term, a reviewed offer and a settlement across these phases.

Begin checking carrier mandates and deployment requirements in Phase 1. An unresolved permission keeps the affected live action disabled. Development with synthetic data can continue. No duration estimates are assumed.

## Phase 1 — Start an agency from an empty installation

1. Install from a clean database without demo data. Set agency name, contacts, numbering, reminder lead time, insurers and enabled products.
2. Apply that identity to screens, correspondence and newly issued documents. Preserve previously issued versions.
3. Exercise solo administration, separate agent and finance roles, sensitive-file access and staff deactivation. Apply permissions in the API as well as the interface.

**Done when** R1 passes twice with distinct agency identities on separate installations. A disabled user loses access, an agent cannot perform a finance-only operation, and a reprinted document retains its original identity. Record the setup steps and the access test results.

**First implementation slice.** Start without seed data, save one agency profile, restart, and generate one branded document. Test that another staff member cannot change the profile without permission. Then inventory remaining hard-coded names and templates.

## Phase 2 — Onboard a client once

1. Separate the primary client from policyholder, insured, contact, payer and interested party. Link people and companies without shared balances or inherited permissions.
2. Provide a previewable, repeatable client import with stable source identifiers, duplicate review and row-level errors. Leave policy dates and opening balances to phases 3 and 6.
3. Record the purpose of collection, applicable evidence checklist, reviewer, verification result and expiry. Assign follow-up for missing evidence. Enforce mandatory checks at the protected action, including direct API calls.

**Done when** R2 passes. Import the same person, company and director relationship twice without duplication. Show independent access and balances. A missing required item blocks the restricted action, creates one follow-up and permits the action only after verification. An imported record never counts as verified by itself.

## Phase 3 — Make coverage reliable on any date

1. Introduce confirmed policy terms independently of Risk Notes. Preserve identifier history and link successor policies when the carrier changes. Keep a future term separate from current cover.
2. Add takeover and effective-dated endorsements, cancellation and reinstatement. Preserve gaps. Emit the change reference, effective date and amount needed for Phase 6. Taking over an existing policy must not issue a new debit or slip.
3. Migrate in a rehearsal database. Backfill only evidenced periods, record provenance and queue conflicting or unknown dates. Compare old and new results on a fixed set of dates before switching portfolio, dashboard and renewal reads together. Rehearse rollback.

**Done when** R4's one-day, family medical, domestic, future term and carrier-switch cases pass on the day before, first day, last day and day after cover. A medical term has no slip. A cancellation gap stays visible after reinstatement. Every migrated record has a source or a review task. Repeating migration produces no duplicates and every projection difference is explained. Keep R4 open for debit, credit and refund verification.

## Phase 4 — Give agents a daily work queue

1. Derive expiries from the confirmed terms. Implement the product renewal default, policy override, lead time, owner, next action, due date, filters and reassignment.
2. Keep non-renewable expiries visible without creating routine work. Allow early manual initiation and preserve the existing version checks. Test duplicate creation separately from concurrent edits.

**Done when** R5 passes for overdue, 0, 30, 31, 60, 61 and 90 days. Reassignment preserves history. Opening the queue twice creates no cases. Two concurrent starts against PostgreSQL produce one open case, and a stale update returns HTTP 409. An agent can take over a policy in Phase 3 and find the correct next action here.

## Phase 5 — Place business through any supported entry path

1. Complete direct placement without a fictional quote. Support competing carrier offers with original documents and authorised calculations with published rate versions.
2. Preserve offer revisions, validity, client instructions and the accepted version. Require reconfirmation after a material change. Keep insurer acceptance separate from the client's request.
3. Exercise motor valuation and fixed third-party tariffs, domestic components, medical members and benefits, and a product without an executable tariff.

**Done when** R3 passes through the staff interface. A valuation change leaves the original quote readable and blocks use of its old acceptance. The accepted offer reaches the correct term without re-entry. An inclusive carrier total is unchanged, unknown components remain unknown, and rerunning a published calculation reproduces its itemised amount to the cent.

## Phase 6 — Reconcile money without changing history

1. Record the creditor, recipient, reference, verification and transaction. Separate direct insurer settlement from agency cash. Match prepayments once, enforce allocation bounds under lock and reject cross-client or duplicate credit.
2. Add dated reversals, credits, refunds, opening balances and statement cutoffs. Connect Phase 3 changes to their financial consequences. Reconcile batches and exports without duplicate debits.
3. Separate expected, earned, received and reversed commission by carrier and term. Exercise authorised synthetic schedules and withholding rules. Keep financing commitments separate from disbursements. Disable unsupported collection or financing paths.

**Done when** R7 produces outstanding KES 40,000 after a screenshot, 25,000 after the first receipt and zero after the second and its replay. Agency cash remains zero. A next-day reversal restores KES 25,000 without changing yesterday's statement. Concurrent allocations cannot overspend. A prior receipt cannot earn a new term's commission. Endorsement debits, cancellation credits and refunds reconcile to the exported totals, closing R4.

## Phase 7 — Complete the manual servicing journey

1. Build on the existing evidence history. Compare the expiring and proposed terms field by field, including omissions. Preserve exceptions and negotiations. Render the reviewed invitation and record delivery separately. A revision invalidates earlier acceptance.
2. Accept independently arriving facts without bypassing prerequisites. On completion, link verified settlement, insurer confirmation and exact dates. Retrying produces one successor term and only the required billing documents and slips.
3. Attach a claim to the term at loss. Track owner, next action, evidence and outcome. Surface authorised claim history at renewal. Allow closure without motor-specific steps.

**Done when** R6 passes the [HealthWatch case](release_checks.md#healthwatch-case) and the second-carrier variant, including the unchanged offer, negotiated phone or email exception, wrong-client attachment, missing evidence, medical renewal and lost case. A screenshot cannot complete a renewal. R8 passes for a prior-term claim. Restricted staff cannot retrieve medical information through search, export, API or file URL. Record the issued invitation, final term and reconciled statement as evidence.

## Phase 8 — Prove the release can be installed and recovered

1. Freeze a candidate revision. Run R1–R8 as a solo agent and with separated roles. Run R9 on a clean installation and an upgrade from the previous schema.
2. Restore both PostgreSQL and document storage. Compare counts, balances and document contents, retry interrupted jobs, verify permissions and rehearse rollback. Document setup, upgrade and recovery.
3. Review [live deployment requirements](01_product_specs.md#8-live-deployment) for the intended agency, including carrier authority, sensitive data, retention, incident handling and financial rules.

**Portfolio release done when** all technical R1–R9 scenarios pass with synthetic data on the same candidate. Another operator can install, demonstrate and restore it using the published instructions. No unresolved defect permits unauthorised access, invented cover, duplicate issuance, financial imbalance or lost history.

**Live deployment done when** the technical release passes and the intended agency has documented applicable approvals, operating rules and responsible owners. Record any disabled features explicitly. A successful demonstration alone cannot clear this gate.

## Evidence required to close a phase

For each check, record the phase, R identifier, commit, environment, role, fixture, expected and observed outcome, evidence link and outstanding defect. Mark it **open**, **blocked** or **passed**. A failed prerequisite reopens dependent checks affected by the change.

- Run relevant automated tests, lint and frontend type checking. Add regression coverage for changed rules and rejected actions. Track existing backend type errors separately and introduce no new ones.
- For schema or concurrency changes, verify a fresh PostgreSQL deployment and upgrade with representative synthetic history. The [existing PostgreSQL check](../scripts/test-renewal-postgres.sh) covers migration, renewal evidence and competing edits. Extend coverage for new races.
- At release, run the full [workspace verification commands](../development.md), production build and recovery rehearsal. Record failures or skipped checks explicitly.

## After the manual release

Prioritise selectable-text insurer PDF ingestion. Require a working manual fallback, document provenance, review of uncertain matches and explicit agent confirmation even when no differences are found. Keep website integration, automated sending, OCR, external AI and shared hosting outside the release path.
