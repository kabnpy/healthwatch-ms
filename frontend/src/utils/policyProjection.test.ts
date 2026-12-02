import { describe, expect, it } from "vitest"
import { calculateAnnualCoverageEnd } from "./policyProjection"

describe("calculateAnnualCoverageEnd", () => {
  it("computes inclusive 1-year period (start + 1 year - 1 day) for standard dates", () => {
    expect(calculateAnnualCoverageEnd("2025-01-01")).toBe("2025-12-31")
    expect(calculateAnnualCoverageEnd("2025-06-15")).toBe("2026-06-14")
  })

  it("handles leap year Feb 29 start by clamping to Feb 28 next year minus 1 day", () => {
    expect(calculateAnnualCoverageEnd("2024-02-29")).toBe("2025-02-27")
  })

  it("handles leap year span (e.g. 2024-01-01 -> 2024-12-31)", () => {
    expect(calculateAnnualCoverageEnd("2024-01-01")).toBe("2024-12-31")
  })
})
