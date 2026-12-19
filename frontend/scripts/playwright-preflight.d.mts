export const DEFAULT_SEEDED_POLICY_NUMBER: string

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
  seededPolicyNumber?: string
  fetchImpl?: (url: string, init?: RequestInit) => Promise<Response>
}

export function runPreflight(
  options?: PreflightOptions,
): Promise<PreflightResult>
