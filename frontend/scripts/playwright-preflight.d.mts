export const SEEDED_POLICY_NUMBER: string
export const SEEDED_RENEWAL_POLICY_NUMBER: string

export interface PreflightCheck {
  name: string
  ok: boolean
  detail: string
}

export interface PreflightResult {
  ok: boolean
  checks: PreflightCheck[]
  errors: string[]
}

export interface PreflightOptions {
  apiUrl?: string
  mailpitUrl?: string
  firstSuperuser?: string
  firstSuperuserPassword?: string
  fetchImpl?: (url: string, init?: RequestInit) => Promise<Response>
  pageSize?: number
  maxPages?: number
}

export function runPreflight(
  options?: PreflightOptions,
): Promise<PreflightResult>
