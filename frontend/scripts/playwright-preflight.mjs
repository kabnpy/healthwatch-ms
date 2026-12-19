import { pathToFileURL } from "node:url"

export const DEFAULT_SEEDED_POLICY_NUMBER = "010/070/1/012473/2017"

function normalizeBaseUrl(url) {
  return url.replace(/\/+$/, "")
}

async function safeFetch(fetchImpl, url, options) {
  try {
    return await fetchImpl(url, options)
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    return {
      ok: false,
      status: 0,
      statusText: message,
      json: async () => ({}),
    }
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
  const seededPolicyNumber =
    options.seededPolicyNumber ??
    process.env.PLAYWRIGHT_SEEDED_POLICY_NUMBER ??
    DEFAULT_SEEDED_POLICY_NUMBER
  const fetchImpl = options.fetchImpl ?? fetch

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
  const healthUrl = `${apiUrl}/api/v1/utils/health-check/`
  const healthRes = await safeFetch(fetchImpl, healthUrl)
  if (!healthRes.ok) {
    const detail = `API readiness failed (${healthUrl}): status ${healthRes.status || "unreachable"}`
    checks.push({ name: "api", ok: false, detail })
    errors.push(detail)
  } else {
    checks.push({
      name: "api",
      ok: true,
      detail: `API healthy at ${apiUrl}`,
    })
  }

  // 3. Mailpit readiness
  const mailpitCheckUrl = `${mailpitUrl}/api/v1/messages`
  const mailpitRes = await safeFetch(fetchImpl, mailpitCheckUrl)
  if (!mailpitRes.ok) {
    const detail = `Mailpit readiness failed (${mailpitCheckUrl}): status ${mailpitRes.status || "unreachable"}`
    checks.push({ name: "mailpit", ok: false, detail })
    errors.push(detail)
  } else {
    checks.push({
      name: "mailpit",
      ok: true,
      detail: `Mailpit reachable at ${mailpitUrl}`,
    })
  }

  // 4. Shared disposable login
  let accessToken = null
  if (missingCreds.length === 0 && healthRes.ok) {
    const loginUrl = `${apiUrl}/api/v1/login/access-token`
    const body = new URLSearchParams({
      username: firstSuperuser,
      password: firstSuperuserPassword,
    })
    const loginRes = await safeFetch(fetchImpl, loginUrl, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
    })
    if (!loginRes.ok) {
      const detail = `Administrator login failed (${loginUrl}): status ${loginRes.status || "unreachable"}`
      checks.push({ name: "login", ok: false, detail })
      errors.push(detail)
    } else {
      const data = await loginRes.json()
      if (!data?.access_token) {
        const detail =
          "Administrator login response did not include an access_token"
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
  } else {
    checks.push({
      name: "login",
      ok: false,
      detail: "Skipped login check because credentials or API check failed",
    })
  }

  // 5. Known seeded policy
  if (accessToken) {
    const policiesUrl = `${apiUrl}/api/v1/policies/?limit=100`
    const policiesRes = await safeFetch(fetchImpl, policiesUrl, {
      headers: { Authorization: `Bearer ${accessToken}` },
    })
    if (!policiesRes.ok) {
      const detail = `Seeded policy check failed (${policiesUrl}): status ${policiesRes.status || "unreachable"}`
      checks.push({ name: "seeded_policy", ok: false, detail })
      errors.push(detail)
    } else {
      const body = await policiesRes.json()
      const policies = Array.isArray(body?.data) ? body.data : []
      const found = policies.some(
        (row) => row?.policy_number === seededPolicyNumber,
      )
      if (!found) {
        const detail = `Seeded policy ${seededPolicyNumber} not found in ${policiesUrl}. Run: python -m app.seed_mock_data`
        checks.push({ name: "seeded_policy", ok: false, detail })
        errors.push(detail)
      } else {
        checks.push({
          name: "seeded_policy",
          ok: true,
          detail: `Seeded policy ${seededPolicyNumber} is present`,
        })
      }
    }
  } else {
    checks.push({
      name: "seeded_policy",
      ok: false,
      detail: "Skipped seeded policy check because login check did not succeed",
    })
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
