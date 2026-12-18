# Agency release checks

Use synthetic data. A checked-in specification or a passing unit test alone does not certify a deployment. Run these journeys first with a solo agent and then with separate agent and finance accounts. Record version, environment, result and remaining defects for each. Unverified items remain open.

| ID | Exercise and expected result | Starting point and remaining work |
| --- | --- | --- |
| R1 | Start empty, configure a second agency name and create a staff user. Its documents and messages contain no HealthWatch contact details. Disable staff and verify access ceases. | Admin and login exist. Verify all templates and configuration. |
| R2 | Import a client, company and director with a relationship. Retrying preserves identifiers, independent balances and access. Missing KYC creates a task. Attempting restricted issuance fails. | Client records exist. Complete roles, relationship, import, evidence and permission tests. |
| R3 | Enter direct placement, two competing carrier offers and a locally calculated motor offer. Change valuation, retain the old version and require fresh acceptance. Register a product without a tariff. | Exercise the catalog and calculator. Complete offer versioning and direct intake. |
| R4 | Register one day of cover, a family medical term without a slip, a domestic package and a future renewal. Read on both sides of each date boundary. Switch carrier and preserve history. | Replace the annual fallback with confirmed dated terms. Verify endorsement, cancellation and reinstatement history. |
| R5 | Open the renewal desk at 90, 30 and zero days. Suppress non-renewable work. Start manually and race a second staff member. One open case survives. Stale edits return 409. | Horizon and version checks exist. Verify configurable eligibility, assignment and real PostgreSQL concurrency. |
| R6 | Run the HealthWatch case below. A medical renewal uses the prior term and never issues a slip. Replaying a request never duplicates a transaction. | Verify manual review, revision history, rendering, payment and carrier evidence together. |
| R7 | Record KES 40,000 due, screenshot, direct receipts of 15,000 and 25,000 and a duplicate. Outstanding should be 40,000, 25,000, zero and zero. Agency cash remains zero. Reverse the last receipt tomorrow. Today's statement stays unchanged. | Complete recipient-specific allocation, dated reversals, historical statements and commission matching. |
| R8 | Record a claim for a prior term, follow up, close without repairs and find it at renewal. A user without medical permission cannot see it through search, exports or file links. | Verify claim variants, next actions and sensitive access. |
| R9 | Restore a database and file backup into a clean environment. Reopen an issued document after a branding change. Reconcile record counts and balances, retry interrupted jobs and run migration tests on PostgreSQL. | Test deployment, recovery and privacy controls. Obtain applicable market and carrier approvals in the [deployment requirements](01_product_specs.md#8-live-deployment). |

## HealthWatch case

For a synthetic motor client, load an expiring term and Risk Note with KES 60,000 premium. Record a KES 70,000 insurer notice. A second client’s attachment must fail. Compare the terms. Mark an omitted courtesy car benefit unknown. Record the insurer contact, date and phone agreement retaining KES 60,000, or attach the confirming email. Retain the 70,000 proposal. Require agent review even if the price is unchanged. Try the alternative written evidence path with and without a reason. Only the documented exception succeeds.

Record the invitation, client instructions, carrier receipt and confirmed schedule. Check the Risk Note against the negotiated amount and exact dates. A screenshot alone cannot complete the renewal. Closing a different renewal as lost preserves the expiring cover. Repeat with a different carrier, a no-change notice and no local rate table.

## Delivery order

Stabilise test isolation and evidence checks first. Finish R1–R4 before converting legacy coverage dates, then complete R5–R8 with their reporting paths. Treat R9 as a live deployment gate. Once the manual application passes, prioritise insurer PDF ingestion. Keep website integration separate.
