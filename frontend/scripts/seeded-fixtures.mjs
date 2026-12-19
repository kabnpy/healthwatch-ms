export const SEEDED_CLIENT_NAME = "Agnes Njoki Mwangi"
export const SEEDED_POLICY_NUMBER = "010/070/1/012473/2017"
export const SEEDED_RENEWAL_POLICY_NUMBER = "JUB/POL/MOT/2024/09124"

export const DEFAULT_POLICY_PAGE_SIZE = 100
export const DEFAULT_POLICY_MAX_PAGES = 20

function normalizeBaseUrl(url) {
  return String(url).replace(/\/+$/, "")
}

export async function findPolicyByNumber({
  apiUrl,
  accessToken,
  policyNumber,
  fetchImpl = fetch,
  pageSize = DEFAULT_POLICY_PAGE_SIZE,
  maxPages = DEFAULT_POLICY_MAX_PAGES,
}) {
  const baseUrl = normalizeBaseUrl(apiUrl)
  const headers = accessToken ? { Authorization: `Bearer ${accessToken}` } : {}
  const limit = Math.max(1, Number(pageSize) || DEFAULT_POLICY_PAGE_SIZE)
  const limitPages = Math.max(1, Number(maxPages) || DEFAULT_POLICY_MAX_PAGES)

  let skip = 0
  for (let page = 0; page < limitPages; page += 1) {
    const url = `${baseUrl}/api/v1/policies/?skip=${skip}&limit=${limit}`
    let res
    try {
      res = await fetchImpl(url, { headers })
    } catch {
      return { ok: false, reason: "unreachable", status: 0 }
    }

    if (!res?.ok) {
      return {
        ok: false,
        reason: "http_error",
        status: Number(res?.status) || 0,
      }
    }

    let body
    try {
      body = await res.json()
    } catch {
      return {
        ok: false,
        reason: "malformed_json",
        status: Number(res.status) || 200,
      }
    }

    if (!body || !Array.isArray(body.data)) {
      return {
        ok: false,
        reason: "invalid_payload",
        status: Number(res.status) || 200,
      }
    }

    const match = body.data.find((row) => row?.policy_number === policyNumber)
    if (match) {
      const hasValidId = typeof match.id === "string" && match.id.trim() !== ""
      const hasValidClientId =
        typeof match.client_id === "string" && match.client_id.trim() !== ""
      if (!hasValidId || !hasValidClientId) {
        return {
          ok: false,
          reason: "invalid_payload",
          status: Number(res.status) || 200,
        }
      }
      return { ok: true, policy: match, pagesScanned: page + 1 }
    }

    const received = body.data.length
    const totalCount =
      typeof body.count === "number" && Number.isFinite(body.count)
        ? body.count
        : null

    if (received === 0) {
      return { ok: false, reason: "not_found", pagesScanned: page + 1 }
    }

    skip += received
    if (totalCount !== null && skip >= totalCount) {
      return { ok: false, reason: "not_found", pagesScanned: page + 1 }
    }
    if (totalCount === null && received < limit) {
      return { ok: false, reason: "not_found", pagesScanned: page + 1 }
    }
  }

  return {
    ok: false,
    reason: "pagination_limit",
    pagesScanned: limitPages,
  }
}
