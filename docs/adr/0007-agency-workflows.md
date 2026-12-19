---
status: accepted
---

# Agency records and evidence

The [agency baseline](../01_product_specs.md) applies to independent Kenyan agents and small teams. HealthWatch is a reference workflow. A carrier sets terms and confirms insurance. Staff record what happened, who confirmed it and when. The following decisions resolve conflicts with previous records. They describe the target even where a migration is outstanding.

- **ADR 0001, term projection superseded.** A dated PolicyTerm is the coverage authority across products. Risk Notes remain immutable transaction slips. Never create an annual term because no better date exists. Migrate verified periods with source references, leave ambiguous dates for review and compare historical projections before switching reads. Preserve the container and its carrier identity.
- **ADR 0002, settlement extended.** Keep the bounded ledger. Separate agency cash from confirmed insurer settlement and reconcile each against the relevant obligation. Never count direct settlement as an agency deposit. Preserve previously recorded receipts. Validate authority before enabling collections.
- **ADR 0003, sequence revised.** Keep single open renewal, explicit actions and version checks. The six stages are a display of progress. Persist the evidence behind each decision. Independent facts may arrive in any order. Recording an insurer notice, checking a revision, inviting a client, confirming payment and confirming coverage remain distinct actions. A call can document an agreed change to evidenced terms. A call alone cannot replace the originating insurer terms.
- **ADR 0004, external prices clarified.** A quoted inclusive total stays inclusive. A recorded external offer can exist without an executable tariff. Never manufacture a breakdown, add charges twice or silently replace an accepted price with a calculator result.
- **ADRs 0005 and 0006 retained.** Immutable snapshots, dated corrections and reproducible outputs apply to reviewed revisions too. Evidence files must remain available while referenced, subject to authorised retention handling.

The first release uses manual review. Extraction can later suggest fields through the same review boundary. It has no authority to mark terms reviewed.
