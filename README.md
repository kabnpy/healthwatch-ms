# HealthWatch MS

A full-stack workspace for a Kenyan insurance agency. Staff can look up a client's policies, trace changes to cover and retrieve the document issued for an earlier transaction.

**Portfolio case study · Development concluded · Synthetic data only**

![Agency dashboard showing upcoming expiries, renewal workload and invoiced premiums](docs/screenshots/dashboard.png)

## What did the original policy cover?

A client calls after a vehicle valuation. The agent needs to find the original insured amount and check whether the policy has since changed. In the paper workflow, that meant finding the client's folder and comparing printed schedules. Here, the agent can follow one policy through its transaction history.

| 1. Find the client | 2. Open the motor policy |
| --- | --- |
| [![Searchable client directory](docs/screenshots/clients.png)](docs/screenshots/clients.png) | [![Agnes Mwangi’s active motor policy](docs/screenshots/portfolio.png)](docs/screenshots/portfolio.png) |
| In **Clients**, search for **Agnes Njoki Mwangi**. | Select **Motor Private - KCM 780L** under **Policies**. |

### 3. Trace the change

Open **Risk Note Versions**. The original entry is marked **Replaced**. The second row records an endorsement, a change to an existing policy.

![Transaction history with the original issue and subsequent endorsement](docs/screenshots/history.png)

### 4. Retrieve the original schedule

Choose **View** on the **New Business** row, then **Full Page**. The original schedule records **KES 4,700,000**. The [demo endorsement](backend/app/seeds/portfolios_data.py#L111-L130) raised the value to **KES 5,000,000**. Keeping the earlier document lets the agent answer the historical question even after the change.

[<img src="docs/screenshots/print.png" width="620" alt="Replaced Risk Note showing the original vehicle value and itemised premium">](docs/screenshots/print.png)

## Engineering decisions

The React and TypeScript frontend uses TanStack Router and Query. A generated OpenAPI client connects it to FastAPI. Python services implement business rules and persist records in PostgreSQL through SQLModel. Alembic manages schema changes.

| Problem | Design choice |
| --- | --- |
| An endorsement changes the policy while the original document still matters. | [Separate policy identity from transaction snapshots](docs/adr/0001-policy-container-and-transactional-snapshots.md) so earlier versions remain accessible. |
| An insurer may change its rates between quotes. | [Version the rate tables](docs/adr/0004-versioned-deterministic-rating-engine.md) and retain calculation inputs and results for later inspection. |
| A client can submit proof before funds are verified. | [Track payment evidence and allocations separately](docs/adr/0002-bounded-payment-ledger-and-evidence-separation.md) so uploading a document does not reduce an invoice balance. |

## Run the demo locally

Use a fresh checkout and an empty local database. Install Bun, uv, Python 3.14 and either Podman or Docker with Compose.

```sh
bun install --frozen-lockfile
(cd backend && uv sync --frozen)
cp .env.example .env
```

In the root `.env`, replace the placeholders for `SECRET_KEY`, `POSTGRES_PASSWORD` and `FIRST_SUPERUSER_PASSWORD` with distinct random values. Set `FIRST_SUPERUSER` to the email you want to use for the demo.

```sh
SEED_DEMO_DATA=true bun run dev
```

Open [localhost:5173](http://localhost:5173) and sign in with the administrator credentials from `.env`. On subsequent starts use `bun run dev` without the seed flag. See the [development guide](development.md) for service ports and troubleshooting.

## Verification and limits

The portfolio walkthrough used a production frontend build, a fresh PostgreSQL 17 database and Chrome. At [the audited application commit](https://github.com/kabnpy/healthwatch-ms/commit/87735cf6ae07ea74f134a789d65bfe3e9405364c), 249 frontend tests and 308 backend tests passed locally, with one backend test skipped. Run `bun run test:frontend`, `bun run test:backend` and `bun run typecheck` to repeat the local checks. [Browser tests run in GitHub Actions](https://github.com/kabnpy/healthwatch-ms/actions/runs/50467500643).

**Production acceptance is incomplete.** The [specification](docs/01_product_specs.md) and [release checklist](docs/release_checks.md) describe intended behaviour. Use this project with synthetic records only.

- The demo coverage summary shows the endorsed value while the vehicle row retains the original amount.
- Future renewals can displace current coverage dates in some views. Annual date defaults also need review.
- A quote with no separate net amount can show the gross total as the net premium on a Risk Note.

The most useful lesson from the walkthrough was that preserving history solves only half the problem. The current policy summary and the vehicle record also need to agree after every change. A regression test for that workflow should compare both views with the original document.

[Domain glossary](GLOSSARY.md) · [Architecture decisions](docs/adr/) · [MIT license](LICENSE)
