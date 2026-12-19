import fs from "node:fs"
import path from "node:path"
import { describe, expect, it } from "vitest"
import {
  runPreflight,
  SEEDED_POLICY_NUMBER,
  SEEDED_RENEWAL_POLICY_NUMBER,
} from "../../scripts/playwright-preflight.mjs"
import { findPolicyByNumber } from "../../scripts/seeded-fixtures.mjs"
import {
  buildMarkdownSummary,
  summarizePlaywrightReport,
  validateSummaries,
} from "../../scripts/summarize-playwright-results.mjs"

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

function malformedJsonResponse(rawBody: string, status = 200) {
  return new Response(rawBody, {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

function makePolicyFetch(
  pages: Array<
    Array<{ policy_number: string; id?: string; client_id?: string }>
  >,
  totalCount: number,
) {
  return async (url: string) => {
    if (url.endsWith("/api/v1/utils/health-check/")) {
      return jsonResponse(true)
    }
    if (url.endsWith("/api/v1/messages")) {
      return jsonResponse({ messages: [] })
    }
    if (url.endsWith("/api/v1/login/access-token")) {
      return jsonResponse({ access_token: "test-token" })
    }
    if (url.includes("/api/v1/policies/")) {
      const parsed = new URL(url)
      const skip = Number(parsed.searchParams.get("skip") ?? "0")
      const limit = Number(parsed.searchParams.get("limit") ?? "100")
      const pageIndex = Math.floor(skip / limit)
      const data = pages[pageIndex] ?? []
      return jsonResponse({ data, count: totalCount })
    }
    return new Response("not found", { status: 404 })
  }
}

describe("playwright-preflight", () => {
  it("passes when API, login, Mailpit, and both seeded policies are ready", async () => {
    const result = await runPreflight({
      apiUrl: "http://localhost:8000",
      mailpitUrl: "http://localhost:1080",
      firstSuperuser: "admin@example.com",
      firstSuperuserPassword: "super-secret-value",
      fetchImpl: makePolicyFetch(
        [
          [
            {
              id: "p1",
              client_id: "c1",
              policy_number: SEEDED_POLICY_NUMBER,
            },
            {
              id: "p2",
              client_id: "c2",
              policy_number: SEEDED_RENEWAL_POLICY_NUMBER,
            },
          ],
        ],
        2,
      ),
    })

    expect(result.ok).toBe(true)
    expect(result.errors).toEqual([])
    expect(JSON.stringify(result)).not.toContain("super-secret-value")
  })

  it("omits sentinel secrets in URL userinfo, query strings, malformed bodies, and thrown errors", async () => {
    const sentinels = [
      "SENTINEL_USERINFO_PASS",
      "SENTINEL_QUERY_TOKEN",
      "SENTINEL_MAILPIT_SECRET",
      "SENTINEL_THROW_TEXT",
      "SENTINEL_LOGIN_BODY",
      "SENTINEL_SUPERUSER_PASS",
    ]

    const result = await runPreflight({
      apiUrl: `http://admin:${sentinels[0]}@localhost:8000/?token=${sentinels[1]}`,
      mailpitUrl: `http://localhost:1080/?key=${sentinels[2]}`,
      firstSuperuser: "admin@example.com",
      firstSuperuserPassword: sentinels[5],
      fetchImpl: async (url: string) => {
        if (url.includes("/api/v1/utils/health-check/")) {
          throw new Error(`boom ${sentinels[3]} ${url}`)
        }
        if (url.includes("/api/v1/messages")) {
          return malformedJsonResponse(`bad ${sentinels[4]}`, 502)
        }
        return malformedJsonResponse(`bad ${sentinels[4]}`, 200)
      },
    })

    expect(result.ok).toBe(false)
    const serialized = JSON.stringify(result)
    for (const sentinel of sentinels) {
      expect(serialized).not.toContain(sentinel)
    }
    expect(result.checks.find((c) => c.name === "api")?.detail).toContain(
      "unreachable",
    )
    expect(result.checks.find((c) => c.name === "mailpit")?.detail).toContain(
      "status 502",
    )
  })

  it("treats malformed JSON on successful login response as a named failure", async () => {
    const sentinel = "SENTINEL_RAW_LOGIN_PAYLOAD"
    const result = await runPreflight({
      apiUrl: "http://localhost:8000",
      mailpitUrl: "http://localhost:1080",
      firstSuperuser: "admin@example.com",
      firstSuperuserPassword: "secret",
      fetchImpl: async (url: string) => {
        if (url.includes("/api/v1/utils/health-check/")) {
          return jsonResponse(true)
        }
        if (url.includes("/api/v1/messages")) {
          return jsonResponse({ messages: [] })
        }
        if (url.includes("/api/v1/login/access-token")) {
          return malformedJsonResponse(`{invalid ${sentinel}`, 200)
        }
        return new Response("not found", { status: 404 })
      },
    })

    expect(result.ok).toBe(false)
    const loginCheck = result.checks.find((c) => c.name === "login")
    expect(loginCheck?.ok).toBe(false)
    expect(loginCheck?.detail).toContain("malformed JSON")
    expect(JSON.stringify(result)).not.toContain(sentinel)
  })

  it("finds seeded policies beyond the first 100 records and ignores unused env overrides", async () => {
    const previousOverride = process.env.PLAYWRIGHT_SEEDED_POLICY_NUMBER
    process.env.PLAYWRIGHT_SEEDED_POLICY_NUMBER = "WRONG-OVERRIDE-POLICY"
    try {
      const page1 = Array.from({ length: 100 }, (_, i) => ({
        id: `p-${i}`,
        client_id: `c-${i}`,
        policy_number: `OTHER-${i}`,
      }))
      const page2 = [
        {
          id: "target-1",
          client_id: "c-agnes",
          policy_number: SEEDED_POLICY_NUMBER,
        },
        {
          id: "target-2",
          client_id: "c-kiptoo",
          policy_number: SEEDED_RENEWAL_POLICY_NUMBER,
        },
      ]

      const result = await runPreflight({
        apiUrl: "http://localhost:8000",
        mailpitUrl: "http://localhost:1080",
        firstSuperuser: "admin@example.com",
        firstSuperuserPassword: "secret",
        fetchImpl: makePolicyFetch([page1, page2], 102),
      })

      expect(result.ok).toBe(true)
    } finally {
      if (previousOverride === undefined) {
        delete process.env.PLAYWRIGHT_SEEDED_POLICY_NUMBER
      } else {
        process.env.PLAYWRIGHT_SEEDED_POLICY_NUMBER = previousOverride
      }
    }
  })

  it("fails clearly when the seeded policy is absent or pagination limit is hit", async () => {
    const absent = await findPolicyByNumber({
      apiUrl: "http://localhost:8000",
      accessToken: "token",
      policyNumber: SEEDED_POLICY_NUMBER,
      fetchImpl: makePolicyFetch([[{ policy_number: "OTHER-1" }]], 1),
    })
    expect(absent).toEqual({
      ok: false,
      reason: "not_found",
      pagesScanned: 1,
    })

    const limited = await findPolicyByNumber({
      apiUrl: "http://localhost:8000",
      accessToken: "token",
      policyNumber: SEEDED_POLICY_NUMBER,
      pageSize: 1,
      maxPages: 2,
      fetchImpl: makePolicyFetch(
        [
          [{ policy_number: "OTHER-1" }],
          [{ policy_number: "OTHER-2" }],
          [{ policy_number: SEEDED_POLICY_NUMBER }],
        ],
        3,
      ),
    })
    expect(limited).toEqual({
      ok: false,
      reason: "pagination_limit",
      pagesScanned: 2,
    })
  })
})

describe("summarize-playwright-results", () => {
  it("tracks passed, failed, flaky, and skipped separately for browser tests and auth setup", () => {
    const report = {
      suites: [
        {
          specs: [
            {
              file: "auth.setup.ts",
              tests: [
                { projectName: "setup", status: "flaky" },
                { projectName: "setup", status: "skipped" },
              ],
            },
            {
              file: "policy-detail.spec.ts",
              tests: [
                { projectName: "chromium", status: "expected" },
                { projectName: "chromium", status: "flaky" },
                { projectName: "chromium", status: "skipped" },
                { projectName: "chromium", status: "unexpected" },
              ],
            },
          ],
        },
      ],
    }

    const shard1 = summarizePlaywrightReport(report, {
      shardIndex: 1,
      shardTotal: 1,
    })

    expect(shard1.setup).toEqual({
      passed: 0,
      failed: 0,
      flaky: 1,
      skipped: 1,
    })
    expect(shard1.tests).toEqual({
      passed: 1,
      failed: 1,
      flaky: 1,
      skipped: 1,
    })

    const result = buildMarkdownSummary({
      summaries: [shard1],
      expectedShards: 1,
      blobCount: 1,
    })
    expect(result.complete).toBe(true)
    expect(result.browserFailures).toBe(1)
    expect(result.markdown).toContain("| 1/1 | 1 | 1 | 1 | 1 | 0 | 0 | 1 | 1 |")
    expect(result.markdown).toContain(
      "| **Total** | **1** | **1** | **1** | **1** | **0** | **0** | **1** | **1** |",
    )
  })

  it("marks missing, duplicate, malformed, and out-of-range summaries incomplete without partial totals", () => {
    const valid1 = {
      shardIndex: 1,
      shardTotal: 3,
      tests: { passed: 10, failed: 0, flaky: 0, skipped: 0 },
      setup: { passed: 1, failed: 0, flaky: 0, skipped: 0 },
      totalIncludingSetup: { passed: 11, failed: 0, flaky: 0, skipped: 0 },
    }
    const duplicate1 = { ...valid1 }
    const outOfRange = { ...valid1, shardIndex: 4 }
    const wrongTotal = { ...valid1, shardIndex: 2, shardTotal: 4 }

    const validation = validateSummaries({
      summaries: [valid1, duplicate1, outOfRange, wrongTotal],
      malformedFiles: ["summary-3.json"],
      expectedShards: 3,
    })

    expect(validation.ok).toBe(false)
    expect(validation.missingShards).toEqual([2, 3])
    expect(validation.summaryErrors.join("\n")).toContain("summary-3.json")
    expect(validation.summaryErrors.join("\n")).toContain("Duplicate")
    expect(validation.summaryErrors.join("\n")).toContain(
      "out of expected range",
    )
    expect(validation.summaryErrors.join("\n")).toContain("shardTotal=4")

    const summary = buildMarkdownSummary({
      summaries: [valid1, duplicate1, outOfRange, wrongTotal],
      malformedFiles: ["summary-3.json"],
      expectedShards: 3,
      blobCount: 2,
    })

    expect(summary.complete).toBe(false)
    expect(summary.blobOk).toBe(false)
    expect(summary.summaryOk).toBe(false)
    expect(summary.totals).toBeNull()
    expect(summary.markdown).toContain("**Report completeness:** Incomplete")
    expect(summary.markdown).toContain("**Incomplete (1/3)**")
    expect(summary.markdown).not.toContain("| **Total** |")
    expect(summary.markdown).toContain("Blob artifact error:")
    expect(summary.markdown).toContain("Summary report error:")
  })
})

describe("root package.json e2e wiring", () => {
  it("runs preflight before playwright and forwards arguments", () => {
    const pkgPath = path.resolve(__dirname, "../../../package.json")
    const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"))
    const e2eScript: string = pkg.scripts["test:e2e"]

    expect(pkg.scripts["test:e2e:preflight"]).toBe(
      "bun frontend/scripts/playwright-preflight.mjs",
    )
    expect(e2eScript).toContain("playwright-preflight.mjs")
    expect(e2eScript).toContain("&&")
    expect(e2eScript).toContain('"$@"')
    expect(e2eScript.indexOf("playwright-preflight.mjs")).toBeLessThan(
      e2eScript.indexOf("playwright test"),
    )
  })
})
