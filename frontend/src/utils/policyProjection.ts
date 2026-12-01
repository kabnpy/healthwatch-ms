/**
 * Canonical pure in-process Policy & RiskNote projection module.
 *
 * Consolidates:
 * - Inclusive annual period math (`start + 1 year - 1 day`)
 * - Policy display naming (`getPolicyDisplayName`)
 * - Cover snapshot normalization (`extractCoverSummary`, `normalizeCoverSnapshot`)
 * - Policy detail view-model projection (`derivePolicyDetailViewModel`)
 */

export {
  type CoverSummary,
  extractCoverSummary,
} from "./coverSnapshot"
export { getPolicyDisplayName } from "./insurance"
export {
  derivePolicyDetailViewModel,
  type PolicyDetailViewModel,
} from "./policyDetailViewModel"

/**
 * Compute inclusive 1-year coverage_end (`start + 1 year - 1 day`).
 * Handles Feb 29 start dates by clamping to Feb 28 of the next year before subtracting 1 day.
 */
export function calculateAnnualCoverageEnd(startDate: string | Date): string {
  const iso =
    typeof startDate === "string"
      ? startDate.slice(0, 10)
      : startDate.toISOString().slice(0, 10)

  const [yStr, mStr, dStr] = iso.split("-")
  const year = Number(yStr)
  const month = Number(mStr) // 1-12
  const day = Number(dStr) // 1-31

  const nextYear = year + 1
  const isNextLeap =
    (nextYear % 4 === 0 && nextYear % 100 !== 0) || nextYear % 400 === 0
  const clampedDay = month === 2 && day === 29 && !isNextLeap ? 28 : day

  const end = new Date(Date.UTC(nextYear, month - 1, clampedDay))
  end.setUTCDate(end.getUTCDate() - 1)
  return end.toISOString().slice(0, 10)
}
