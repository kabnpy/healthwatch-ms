import { describe, expect, it } from "vitest"
import {
  DEFAULT_SEEDED_POLICY_NUMBER,
  runPreflight,
} from "../../scripts/playwright-preflight.mjs"
import {
  buildMarkdownSummary,
  summarizePlaywrightReport,
} from "../../scripts/summarize-playwright-results.mjs"

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

describe("playwright-preflight", () => {
  it("passes when API, login, Mailpit, and seeded policy are ready", async () => {
    const mockFetch = async (url: string) => {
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
        return jsonResponse({
          data: [{ policy_number: DEFAULT_SEEDED_POLICY_NUMBER }],
        })
      }
      return new Response("not found", { status: 404 })
    }

    const result = await runPreflight({
      apiUrl: "http://localhost:8000",
      mailpitUrl: "http://localhost:1080",
      firstSuperuser: "admin@example.com",
      firstSuperuserPassword: "super-secret-value",
      fetchImpl: mockFetch,
    })

    expect(result.ok).toBe(true)
    expect(result.errors).toEqual([])
    expect(JSON.stringify(result)).not.toContain("super-secret-value")
  })

  it("reports missing credentials without leaking password values", async () => {
    const result = await runPreflight({
      apiUrl: "http://localhost:8000",
      mailpitUrl: "http://localhost:1080",
      firstSuperuser: "",
      firstSuperuserPassword: "do-not-print-this-secret",
      fetchImpl: async () => jsonResponse(true),
    })

    expect(result.ok).toBe(false)
    expect(result.errors.join("\n")).toContain("FIRST_SUPERUSER")
    expect(JSON.stringify(result)).not.toContain("do-not-print-this-secret")
  })

  it("names missing seeded policy explicitly", async () => {
    const mockFetch = async (url: string) => {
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
        return jsonResponse({ data: [{ policy_number: "OTHER-001" }] })
      }
      return new Response("not found", { status: 404 })
    }

    const result = await runPreflight({
      apiUrl: "http://localhost:8000",
      mailpitUrl: "http://localhost:1080",
      firstSuperuser: "admin@example.com",
      firstSuperuserPassword: "secret",
      fetchImpl: mockFetch,
    })

    expect(result.ok).toBe(false)
    expect(result.errors.join("\n")).toContain(DEFAULT_SEEDED_POLICY_NUMBER)
    expect(result.errors.join("\n")).toContain("seed_mock_data")
  })
})

describe("summarize-playwright-results", () => {
  it("separates setup results from test results and builds markdown table", () => {
    const report = {
      suites: [
        {
          specs: [
            {
              file: "auth.setup.ts",
              tests: [{ projectName: "setup", status: "expected" }],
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
      shardTotal: 2,
    })

    expect(shard1.setup).toEqual({
      passed: 1,
      failed: 0,
      flaky: 0,
      skipped: 0,
    })
    expect(shard1.tests).toEqual({
      passed: 1,
      failed: 1,
      flaky: 1,
      skipped: 1,
    })

    const markdown = buildMarkdownSummary({
      summaries: [shard1],
      expectedShards: 2,
      blobCount: 1,
    })
    expect(markdown).toContain("Blob reports found:** 1 / 2")
    expect(markdown).toContain("| 1/2 | 1 | 1 | 1 | 1 | 1 | 0 |")
    expect(markdown).toContain("| **Total** | **1** | **1** | **1** | **1**")
  })
})
