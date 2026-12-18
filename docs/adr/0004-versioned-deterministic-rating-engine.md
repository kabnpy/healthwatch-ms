---
status: accepted
---

# Versioned Deterministic Rating Engine

All premium and statutory levy calculations run through a deterministic rating engine evaluated against immutable, published `RateTableVersion` schedules using Python fixed-point `Decimal` arithmetic (`ROUND_HALF_UP`). Rather than interpolating or silently falling back when an input falls outside configured rate brackets (`[min_value, max_value)`), standard schedule quotes halt with an explicit validation error so agents cannot issue quotes from ambiguous or unapproved rates. When an insurer issues negotiated, fleet, or loaded terms outside a published retail schedule, `PremiumCalculation` permits an explicit, audited `carrier_quoted` override path that still computes deterministic server-side `Decimal` statutory levies (ITL, PHCF, Stamp Duty) and requires both a mandatory override reason and a linked carrier quote `Document`.
