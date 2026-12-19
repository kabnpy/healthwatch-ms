# HealthWatch MS v1 release checks

Use the [frozen specification](01_product_specs.md) for behaviour and report IDs T1–T8, and the [plan](implementation_plan.md) for delivery order. This is the acceptance record template. No result is implied by existing code or earlier test runs.

Run each applicable journey with synthetic data first as a solo operator and then with separate agent and finance accounts. Include denied actions and handovers. Record check ID, commit, environment, roles, fixture, expected and observed outcomes, evidence link and remaining defect. Mark each **open**, **blocked** or **passed**. A skipped check stays open.

## Five end-to-end journeys

| Journey | Connected acceptance run |
| --- | --- |
| J1 Independent installation | R1 → R9. Install the same build under an unrelated agency identity without source changes, issue a document, upgrade and recover it. |
| J2 New business | R2 → R3 → R4 → R7a. Carry one enquiry through registration, competing quotes, acceptance, placement, confirmed cover and direct settlement. Trace the accepted premium through T1–T4 and T7. |
| J3 Portfolio servicing | R2 → R4 → R8 → R5. Take over a portfolio, change cover, record a prior-term claim and retrieve the correct history at renewal. Check T2 and T8. |
| J4 HealthWatch renewal | R5 → R6 with R7a. Carry the negotiated terms into the successor term, documents, settlement and T1/T6. |
| J5 Month-end | R7a → R7b → R9. Close the same reporting month for premium and commission tracking. Reconcile T2–T5 independently without netting commission against premium. |

## R1 — Independent installation and access

- **R1a** Install twice from empty databases under distinct identities. Configure branding, contacts, numbering, reminder periods, insurers, products and rate schedules. Restart. Newly issued outputs and correspondence use the correct identity without HealthWatch defaults. An earlier issue retains its original appearance.
- **R1b** Authenticate, assign permissions and deactivate a user. Unauthenticated, disabled and unauthorised requests fail through UI and API, including existing sessions after deactivation. Agents cannot change administration settings or perform finance-only operations. Retain the actor and history of role changes and sensitive access.

## R2 — Clients and evidence

- **R2a** Start with a minimal enquiry and record its purpose. Import an individual, company and director twice. Preview malformed rows, flag possible duplicates and resolve them without duplicating clients. Distinguish contact, policyholder, insured, dependant and payer. Search by name, phone, PIN, registration and policy number as records become available. Verify portfolio history, activities, files, separate balances and independent permissions.
- **R2b** Move required evidence through missing, collected, rejected, verified and expired states. Check source, scope, verifier, time, expiry and rejection reason. Imports confer no verification. Missing or invalid evidence blocks the restricted action through UI and API. One follow-up remains until resolved. Recheck this against actual placement in R3 and shared work in R5.

## R3 — Offers and placement

- **R3a** Place directly without quote history. Separately compare two external offers and a local quote. Record sources, validity, negotiations, branded output and acceptance. Change valuation. Recover both versions, reject old acceptance and expired terms, then convert the accepted revision without re-entry. Show client instruction, placement request and insurer confirmation independently. Only confirmation can establish cover.
- **R3b** Replay published motor rates at bracket boundaries and minimums. Reject gaps and overlaps. Verify third-party premiums do not change with vehicle value. Reproduce totals to the cent, including half-cent rounding. Check vehicle, usage, valuation validity, riders, excesses and certificate against the selected terms. Preserve an inclusive external premium without duplicated levies. Require evidence and reason for overrides. Block unreconciled itemisation. Serve domestic, family medical and another general product without local tariffs. T1 excludes unconfirmed business and T7 counts neither revisions as new opportunities nor direct placements as quotations.

## R4 — Effective cover and migration

- **R4a** Register one day of cover, a domestic package with distinct components, family medical with dependants and limits, and a future term. Query before, at both boundaries and after expiry. Verify document expiry cannot change cover. An annual default must never fill a missing historical period. Endorse within a term, cancel, reinstate with evidence and preserve the gap. Test number changes and a linked carrier switch. No medical or cancellation slip. Verify the correct historical term in T2.
- **R4b** Rehearse upgrade, repeat migration and roll back on synthetic legacy history. Compare historical dates and totals before switching reads. Every source row has provenance or a review task. Missing dates remain unknown, overlaps are flagged and all differences explained. Repeated takeover creates no duplicate policy, debit or Risk Note.
- **R4c** Reconcile opening balances, endorsement debits, return premiums, credit notes, cancellation and recorded external refunds with R7a. Preserve the original documents and balances at earlier cutoffs.

## R5 — Expiry desk and shared work

- **R5a** Check overdue, 0, 30, 31, 60, 61 and 90 days, alternate lead times, product defaults and policy overrides. Non-renewable cover remains visible without routine work. Reopening the desk creates no case. Allow early manual initiation. Race two starts on PostgreSQL and retain one open case. Race two edits and return HTTP 409 for the stale one.
- **R5b** Filter by owner, insurer, product and period. Assign, reassign, follow up and close work without losing history or changing cover. Exercise expiry, overdue renewal, quotation decision, placement confirmation, missing document, payment verification, outstanding premium, claim and general follow-up. Verify owner, next action and due date. Test representative items first and repeat with each real source workflow by R9.

## R6 — Manual renewal

### HealthWatch case

Start with an expiring motor term and Risk Note at KES 60,000. Attach the KES 70,000 insurer notice. Reject another client's attachment. Compare dates, rates, premiums, levies, values, limits, excesses and benefits. An omitted courtesy car benefit is unknown. Preserve the proposal, then record a phone agreement retaining KES 60,000 with reason, insurer contact, date and author. Repeat with confirming email. A phone note alone cannot replace the original evidence. Alternative written insurer evidence succeeds only with a documented exception.

Require explicit review. Generate the reviewed invitation, record actual communication separately and capture instructions against that version. Revise terms and require fresh review and acceptance. Enter schedule and payment evidence in either order. Neither a screenshot nor a missing confirmation permits completion. Match verified direct settlement through R7a. Replaying completion creates exactly one successor term and no duplicate slips or charges. Check the negotiated amount and exact dates on the applicable Risk Note, confirmed term and reports.

Repeat with another carrier, an unchanged offer without a local tariff and a medical renewal without a slip. Require review in every case. Close a lost or remarketed case with reason, actor and date. Stop routine reminders, preserve existing cover and link any replacement. Check T6 against the cases. Complete the journey manually.

## R7a — Direct premium settlement

Record KES 40,000 due. A screenshot leaves KES 40,000 outstanding. Verify insurer receipts of KES 15,000 and 25,000. Outstanding falls to KES 25,000 and then zero. Replay the second receipt and allocation. Totals stay unchanged. **Agency cash stays zero.** Reverse the second receipt tomorrow. Outstanding returns to KES 25,000 while today's statement still shows zero.

Check payer, recipient, reference, amount, date and evidence. Reject an unauthorised debit note and preserve the obligation. Match an earlier unmatched payment once, split a payment across eligible obligations and reject wrong-client, wrong-recipient and concurrent over-allocation attempts. Verify overdue ageing, authorised debit and credit documents, settlement confirmations and dated corrections. Trace each entry through the client statement and T2–T4.

## R7b — Monthly commission reconciliation

For one insurer, give a finance user **one KES 85,000 payment covering 17 policies** and a statement. Use synthetic earned entitlements of KES 5,000 each on 16 policies and KES 6,000 on the last. Record KES 300 withholding and KES 200 other deductions on the last. Enter the payment once, attach the statement and manually allocate KES 5,000 to each entitlement.

T5 must show KES 86,000 earned, KES 85,000 received and allocated, KES 500 in separately itemised deductions and **KES 500 still owed** on the last policy. Cash left unmatched is zero. The underpayment remains visible as an aged discrepancy after its due date. Replaying submission creates neither a second receipt nor allocations. T3 and T4 remain unchanged.

- Change the product rate, calculation base and earning condition prospectively. Reproduce earlier entitlements. Confirm expected commission stays unearned until the applicable condition is met. An old receipt cannot earn a new term. Verify each insurer, term and transaction link and half-up rounding to cents.
- Reject wrong-insurer and concurrent over-allocation. Enter a later partial receipt, adjustment and reversal with dates and reasons. Reconcile receipt, unmatched, earned, outstanding and reversed totals by insurer and month. Earlier cutoffs remain reproducible. Trace resolution of each difference without silently writing it off.

## R8 — Claims servicing

Record intake, claim reference, incident details, claimant, asset or member, evidence and the term effective at loss. Assign an owner, change status, set a next action and follow-up date. Record a settlement and separately close a declined claim without repairs. Recover both outcomes through authorised renewal history and T8. A user without the relevant sensitive permission cannot retrieve medical or KYC details through UI, API, search, preview, export, print or direct file URL.

## R9 — Release verification

- **R9a Documents.** For every output in [§7](01_product_specs.md#7-claims-documents-and-reporting), compare preview, printable A4 and PDF. Check identity, numbering, authorisation, exact inputs and layout. Reprint after a branding or rate change. Recover an interrupted job without duplicate issue. Confirm restricted files and data remain out of public links, samples and logs.
- **R9b Reports.** Run all eight [standard reports](01_product_specs.md#7-claims-documents-and-reporting) T1–T8 against the same fixture. Verify each required result in the report table. Compare unfiltered and filtered screen, CSV and printed rows, identifiers and totals with their source records. Test empty results, permission exclusions and applicable date, insurer, product, owner and status filters. Repeat every financial view at cutoffs before and after corrections. Retain all eight results.
- **R9c Operations.** Another operator follows installation, upgrade and recovery instructions on PostgreSQL. Test empty and optional synthetic demo setups, consistent navigation, readable forms, actionable empty and error states, migrations and rollback. Check KES display, Nairobi cutoffs around midnight, UTC audit timestamps and preservation of attributed history. Restore the database and document files to a clean environment. Reconcile counts, balances, audit trails, permissions and issued content.
- **Technical release.** Pass J1–J5, R1–R8 and R9a–c on the same candidate with automated verification and recorded operator results. Block release for access leaks, invented cover, duplicate issuance, financial imbalance, lost history or unusable required workflows.
- **Live use.** Separately record agency-specific sign-off, applicable mandates, privacy controls, operating rules, owners and disabled actions under [§8](01_product_specs.md#8-live-deployment). Synthetic success does not authorise live records. [Deferred features](01_product_specs.md#9-scope-exclusions) are outside both gates.
