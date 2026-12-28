export const SEEDED_CLIENT_NAME: string
export const SEEDED_POLICY_NUMBER: string
export const SEEDED_RENEWAL_POLICY_NUMBER: string
export const DEFAULT_POLICY_PAGE_SIZE: number
export const DEFAULT_POLICY_MAX_PAGES: number

export interface PolicyRecord {
  id: string
  client_id: string
  policy_number: string
  [key: string]: unknown
}

export type PolicyLookupResult =
  | {
      ok: true
      policy: PolicyRecord
      pagesScanned: number
    }
  | {
      ok: false
      reason:
        | "unreachable"
        | "http_error"
        | "malformed_json"
        | "invalid_payload"
        | "not_found"
        | "pagination_limit"
      status?: number
      pagesScanned?: number
    }

export function findPolicyByNumber(options: {
  apiUrl: string
  accessToken?: string | null
  policyNumber: string
  fetchImpl?: (url: string, init?: RequestInit) => Promise<Response>
  pageSize?: number
  maxPages?: number
}): Promise<PolicyLookupResult>
