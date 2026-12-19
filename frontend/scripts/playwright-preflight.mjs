import { pathToFileURL } from "node:url"
import {
  DEFAULT_POLICY_MAX_PAGES,
  DEFAULT_POLICY_PAGE_SIZE,
  findPolicyByNumber,
  SEEDED_POLICY_NUMBER,
  SEEDED_RENEWAL_POLICY_NUMBER,
} from "./seeded-fixtures.mjs"

export { SEEDED_POLICY_NUMBER, SEEDED_RENEWAL_POLICY_NUMBER }

function normalizeBaseUrl(url) {
  return String(url).replace(/\/+$/, "")
}

async function safeFetch(fetchImpl, url, options) {
  try {
    return await fetchImpl(url, options)
  } catch {
    return null
  }
}

function formatStatus(res) {
  if (!res) return "unreachable"
  const status = Number(res.status)
  return Number.isFinite(status) && status > 0
    ? `status ${status}`
    : "unreachable"
}

function formatLookupFailure(label, policyNumber, lookup) {
  switch (lookup.reason) {
    case "unreachable":
      return `${label} lookup failed: API is unreachable`
    case "http_error":
      return `${label} lookup failed: API returned status ${lookup.status || 0}`
    case "malformed_json":
      return `${label} lookup failed: API returned malformed JSON`
    case "invalid_payload":
      return `${label} lookup failed: API returned an unexpected payload shape`
    case "pagination_limit":
      return `${label} ${policyNumber} not found within ${lookup.pagesScanned} page(s)`
    default:
      return `${label} ${policyNumber} not found. Run: python -m app.seed_mock_data`
  }
}

export async function runPreflight(options = {}) {
  const apiUrl = normalizeBaseUrl(
    options.apiUrl ?? process.env.VITE_API_URL ?? "http://localhost:8000",
  )
  const mailpitUrl = normalizeBaseUrl(
    options.mailpitUrl ??
      process.env.MAILCATCHER_HOST ??
      "http://localhost:1080",
  )
  const firstSuperuser = options.firstSuperuser ?? process.env.FIRST_SUPERUSER
  const firstSuperuserPassword =
    options.firstSuperuserPassword ?? process.env.FIRST_SUPERUSER_PASSWORD
  const fetchImpl = options.fetchImpl ?? fetch
  const pageSize = options.pageSize ?? DEFAULT_POLICY_PAGE_SIZE
  const maxPages = options.maxPages ?? DEFAULT_POLICY_MAX_PAGES

  const checks = []
  const errors = []

  // 1. Required credentials (never echo secret values)
  const missingCreds = []
  if (!firstSuperuser) missingCreds.push("FIRST_SUPERUSER")
  if (!firstSuperuserPassword) missingCreds.push("FIRST_SUPERUSER_PASSWORD")
  if (missingCreds.length > 0) {
    const detail = `Missing required environment variable(s): ${missingCreds.join(", ")}`
    checks.push({ name: "credentials", ok: false, detail })
    errors.push(detail)
  } else {
    checks.push({
      name: "credentials",
      ok: true,
      detail: "FIRST_SUPERUSER and FIRST_SUPERUSER_PASSWORD are set",
    })
  }

  // 2. API readiness
  const healthRes = await safeFetch(
    fetchImpl,
    `${apiUrl}/api/v1/utils/health-check/`,
  )
  if (!healthRes?.ok) {
    const detail = `API readiness failed: ${formatStatus(healthRes)}`
    checks.push({ name: "api", ok: false, detail })
    errors.push(detail)
  } else {
    checks.push({
      name: "api",
      ok: true,
      detail: "API health check succeeded",
    })
  }

  // 3. Mailpit readiness
  const mailpitRes = await safeFetch(fetchImpl, `${mailpitUrl}/api/v1/messages`)
  if (!mailpitRes?.ok) {
    const detail = `Mailpit readiness failed: ${formatStatus(mailpitRes)}`
    checks.push({ name: "mailpit", ok: false, detail })
    errors.push(detail)
  } else {
    checks.push({
      name: "mailpit",
      ok: true,
      detail: "Mailpit health check succeeded",
    })
  }

  // 4. Shared disposable login
  let accessToken = null
  if (missingCreds.length === 0 && healthRes?.ok) {
    const body = new URLSearchParams({
      username: firstSuperuser,
      password: firstSuperuserPassword,
    })
    const loginRes = await safeFetch(
      fetchImpl,
      `${apiUrl}/api/v1/login/access-token`,
      {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: body.toString(),
      },
    )
    if (!loginRes?.ok) {
      const detail = `Administrator login failed: ${formatStatus(loginRes)}`
      checks.push({ name: "login", ok: false, detail })
      errors.push(detail)
    } else {
      let data
      let jsonParsed = false
      try {
        data = await loginRes.json()
        jsonParsed = true
      } catch {
        const detail = "Administrator login failed: API returned malformed JSON"
        checks.push({ name: "login", ok: false, detail })
        errors.push(detail)
      }

      if (jsonParsed) {
        if (
          typeof data?.access_token !== "string" ||
          data.access_token.trim() === ""
        ) {
          const detail =
            "Administrator login failed: response did not include a valid access_token"
          checks.push({ name: "login", ok: false, detail })
          errors.push(detail)
        } else {
          accessToken = data.access_token
          checks.push({
            name: "login",
            ok: true,
            detail: "Shared disposable administrator login succeeded",
          })
        }
      }
    }
  } else {
    checks.push({
      name: "login",
      ok: false,
      detail: "Skipped login check because credentials or API check failed",
    })
  }

  // 5. Required seeded policies (using the shared bounded-pagination lookup)
  const requiredPolicies = [
    {
      name: "seeded_policy",
      label: "Seeded policy",
      policyNumber: SEEDED_POLICY_NUMBER,
    },
    {
      name: "seeded_renewal_policy",
      label: "Seeded renewal policy",
      policyNumber: SEEDED_RENEWAL_POLICY_NUMBER,
    },
  ]

  for (const fixture of requiredPolicies) {
    if (!accessToken) {
      checks.push({
        name: fixture.name,
        ok: false,
        detail: `Skipped ${fixture.label.toLowerCase()} check because login check did not succeed`,
      })
      continue
    }

    const lookup = await findPolicyByNumber({
      apiUrl,
      accessToken,
      policyNumber: fixture.policyNumber,
      fetchImpl,
      pageSize,
      maxPages,
    })

    if (!lookup.ok) {
      const detail = formatLookupFailure(
        fixture.label,
        fixture.policyNumber,
        lookup,
      )
      checks.push({ name: fixture.name, ok: false, detail })
      errors.push(detail)
    } else {
      checks.push({
        name: fixture.name,
        ok: true,
        detail: `${fixture.label} ${fixture.policyNumber} is present`,
      })
    }
  }

  return {
    ok: errors.length === 0,
    checks,
    errors,
  }
}

async function main() {
  const result = await runPreflight()
  for (const check of result.checks) {
    const prefix = check.ok ? "PASS" : "FAIL"
    console.log(`[preflight] ${prefix} ${check.name}: ${check.detail}`)
  }
  if (!result.ok) {
    console.error(
      `[preflight] Playwright prerequisites not met (${result.errors.length} issue(s)).`,
    )
    process.exitCode = 1
  }
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  await main()
}
