# HealthWatch MS v1 implementation plan

Delivery order for the [frozen specification](01_product_specs.md). The [release checks](release_checks.md) define acceptance, including the five connected journeys. Reuse notes reflect repository inspection at `2641bd2`, not release certification. Preserve working paths and extend them where checks expose gaps. No phase is signed off here.

## Priorities and dependencies

| Phase | Priority | Deliverable | Requires | Exit checks | Reports delivered |
| --- | --- | --- | --- | --- | --- |
| 1 | P0 | Clean installation and controlled staff access | Existing test isolation | R1 | — |
| 2 | P0 | Client intake, relationships and KYC | 1 | R2 | — |
| 3 | P0 | Confirmed policy terms and safe portfolio migration | 2 | R4a–b | T2 policy register |
| 4 | P1 | Expiry desk and shared operational work queue | 3 | R5a–b | T6 renewal performance |
| 5 | P1 | Direct placement, quotations and new business | 3 | R3 | T1 business production, T7 quotation conversion |
| 6 | P0 | Settlement, corrections and commission reconciliation | 3 | R4c, R7a, R7b | T3 premium ageing, T4 payments, T5 commissions, T2 paid amounts |
| 7 | P1 | Complete manual renewals and claims servicing | 4, 5, 6 | R6, R8 | T8 claims, T1 and T6 outcomes |
| 8 | Release gate | Installation, recovery and release verification | 1–7 | R9 and regression of R1–R8 | T1–T8 verified together |

P0 protects access, coverage and money. P1 completes staff workflows. Both are mandatory. Work in table order for a solo implementation. After Phase 3, phases 4–6 can proceed independently using the same term references and synthetic examples. Prioritise Phase 6 when financial integrity is at risk.

Each phase owns its staff interface, permissions, audit history, rejected actions, documents and reports. Include preview and issued versions for documents, filters, CSV, print and applicable cutoffs for reports. Verify locally available behaviour first. Where a check spans phases, use fixtures for downstream inputs, then repeat against the integrated workflow before release. No phase depends on a later one to begin.

## Phase 1 — Clean installation and controlled staff access

**Reuse.** Login, user administration, [role dependencies](../backend/app/api/deps.py), catalog screens, document jobs and rendering. Existing development startup seeds data and some screens and templates contain fixed branding.

**First implementation slice.** Start without seed data, save one agency profile, restart, and generate one branded document. Test that another staff member cannot change the profile without permission. Then inventory remaining hard-coded names and templates.

**Finish.** Separate clean installation from opt-in demo setup. Give administrators control of the settings in [§1](01_product_specs.md#1-purpose-and-boundaries) and access to staff, insurer, product and schedule management. Apply branding and numbering to shared output paths. Verify deactivation, sensitive-file controls, KES formatting and Nairobi business dates against UTC audit records. Identify deployment-specific approvals in parallel without enabling live operation.

**Done when** R1a–b pass on two independently configured installations. Preserve setup instructions, access results and an issued document that survives a branding change.

## Phase 2 — Client intake, relationships and KYC

**Reuse.** Client APIs, portfolio tabs, document storage, activities and search. Separate contact information from verified evidence.

**Finish.** Let staff enter an enquiry, link individuals and companies in distinct roles, preview imports, resolve duplicates, inspect history and balances, and review KYC files. Enforce required checks on protected actions. Record actionable follow-ups for the Phase 4 queue. Keep relationships and checklists simple. Reuse the document vault for evidence. No generated output is due in this phase.

**Done when** R2a–b pass, including repeat imports, denied access and evidence expiry. Demonstrate an outstanding item before verification and its resolution afterwards. Retest placement enforcement in Phase 5.

## Phase 3 — Confirmed policy terms and safe portfolio migration

**Reuse.** Policy and vehicle creation, Risk Note revisions and endorsement calculations in [PolicyService](../backend/app/services/policy.py). Its anniversary fallback conflicts with [ADR 0007](adr/0007-agency-workflows.md).

**Finish.** Let staff register or take over business, see cover on a chosen date, change terms, cancel, reinstate and link carrier switches. Make confirmed PolicyTerm records authoritative. Retain applicable immutable Risk Notes. Backfill evidenced periods with provenance, queue ambiguous dates and compare projections before switching portfolio, dashboard and expiry reads together. Preserve references and amounts for Phase 6. Deliver T2 with unknown payments clearly distinguished from zero.

**Done when** R4a–b pass, including repeatable migration, rollback, historical comparisons and coverage boundaries. Keep the financial effects open under R4c.

## Phase 4 — Expiry desk and shared operational work queue

**Reuse.** Dashboard, renewal horizon, activity timeline, version checks and [competing-edit test](../scripts/test-renewal-postgres.sh). Duplicate initiation needs its own race test.

**Finish.** Give staff one filterable queue with configurable reminders, product and policy eligibility, assignment, next actions, dates and reassignment history. Support manual renewal starts. Show T6 from eligible expiries and recorded outcomes. Use existing files and follow-ups here. No new document is required. Connect later sources as they land. Reminders stay internal.

**Done when** R5a–b pass for expiry and available tasks, with fixtures for remaining categories. Demonstrate a takeover appearing once under the correct owner and one open case after concurrent starts.

## Phase 5 — Direct placement, quotations and new business

**Reuse.** Catalog, versioned rate tables, persisted calculations, policy creation and document renderer. A calculation alone does not represent a client-accepted offer.

**Finish.** Support direct instructions, competing external quotations and local motor pricing. Compare and negotiate immutable revisions, produce branded quotations and convert acceptance into a placement request. Track pending confirmation, then register cover once. Deliver T1 and T7. Expose undecided quotes and unconfirmed placements to the queue. Keep domestic and medical usable with external premiums.

**Done when** R3a–b and the R2 placement restriction pass. Demonstrate all three paths, a revised valuation and a tariff-free placement. Reconcile reports to offers and confirmed transactions. Verify settlement separately in J2.

## Phase 6 — Settlement, corrections and commission reconciliation

**Reuse.** [Client ledger](../backend/app/services/client_ledger.py), payment and allocation locks, invoices, statement snapshots and CSV utility. Current reversal paths mutate status. [CommissionService](../backend/app/services/commission.py) provides schedules and calculations with policy-level receipt checks. Extend these foundations to transaction-level history.

**Premium workflow.** Finance records obligations and direct insurer confirmations, verifies proof, matches partial or unapplied payments and resolves overdue items. Implement dated corrections, reversals and cutoff reconstruction. Issue authorised invoices or debit notes, credit notes, direct settlement confirmations and client statements. Feed verification and arrears work to the queue. Complete T2 paid amounts, T3 and T4.

**Commission workflow.** Finance must reconcile an insurer payment of KES 85,000 covering 17 policies under [R7b](release_checks.md#r7b--monthly-commission-reconciliation). Configure arrangements, recognise individual entitlements and record actual deductions. Attach a statement, allocate one insurer payment manually across terms and investigate differences. Deliver T5 with monthly reconciliation, partial payments, ageing, adjustments and reversals. Keep commission receipts separate from premium obligations.

**Done when** R4c, R7a and R7b each pass. Require independent evidence for the KES 40,000 premium case and the commission case. Reconcile source rows, historical statements and T2–T5. No agency cash collection, remittance, financing or monthly billing work is required.

## Phase 7 — Complete manual renewals and claims servicing

**Reuse.** [Renewal decisions](../backend/app/services/renewal.py), evidence uploads, premium review, staged transitions and [claim APIs](../backend/app/api/routes/claims.py). The current screen records external invitations. Its receipt milestone does not post settlement. Extend the manual path instead of assuming these steps complete it.

**Finish.** Compare cover field by field, preserve negotiations and generate the reviewed invitation. Record actual communication and independently arriving milestones. Link Phase 6 settlement and issue the confirmed successor and applicable documents once. Complete T1 and T6 outcomes. Build the claims workspace with follow-up and closure, term-at-loss history and T8. Connect all remaining queue sources and protect medical details.

**Done when** R6 and R8 pass, including [HealthWatch](release_checks.md#healthwatch-case), the alternate carrier and medical variants. Trace the final invitation, instructions, settlement and dates. Repeat R5b with real workflow events on synthetic records. No extraction or specialised claims administration is required.

## Phase 8 — Installation, recovery and release verification

**Reuse.** Alembic migrations, isolated pytest, Vitest, PostgreSQL checks, deployment scripts, document snapshots and [development instructions](../development.md). They provide components of a recovery rehearsal.

**Finish.** Freeze a candidate. Give an independent operator the installation, upgrade, backup and recovery instructions and a separate synthetic demonstration dataset. Exercise empty and populated screens, resolve usability blockers, restore database and files, replay failed jobs and verify every document and report.

**Done when** R9a–c and all five journeys pass on the same candidate under the applicable roles. Record the technical release decision separately from approval for live use under [§8](01_product_specs.md#8-live-deployment). An unresolved deployment permission keeps the affected live action disabled.

## Phase verification

Use the [acceptance record](release_checks.md) for each exit. Reopen affected checks when a dependency regresses.

- Run relevant automated tests, lint and frontend type checking. Add regression coverage for changed rules and rejected actions. Track existing backend type errors separately and introduce no new ones.
- For schema or concurrency changes, verify a fresh PostgreSQL deployment and upgrade with representative synthetic history. The [existing PostgreSQL check](../scripts/test-renewal-postgres.sh) covers migration, renewal evidence and competing edits. Extend coverage for new races.
- At release, run the full [workspace verification commands](../development.md), production build and recovery rehearsal. Record failures or skipped checks explicitly.

## After the manual release

Insurer PDF extraction remains first. Apply the [freeze and exclusions](01_product_specs.md#9-scope-exclusions) to all other requests. Do not schedule removal or certification of isolated deferred features.
