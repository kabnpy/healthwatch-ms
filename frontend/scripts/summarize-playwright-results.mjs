import fs from "node:fs"
import path from "node:path"
import { pathToFileURL } from "node:url"

const STATUS_KEYS = ["passed", "failed", "flaky", "skipped"]

function emptyCounts() {
  return {
    passed: 0,
    failed: 0,
    flaky: 0,
    skipped: 0,
  }
}

function isValidCounts(obj) {
  if (!obj || typeof obj !== "object") return false
  return STATUS_KEYS.every((key) => Number.isInteger(obj[key]) && obj[key] >= 0)
}

function countTotal(counts) {
  return STATUS_KEYS.reduce((sum, key) => sum + (counts?.[key] ?? 0), 0)
}

function classifyTestStatus(test) {
  switch (test?.status) {
    case "expected":
      return "passed"
    case "unexpected":
      return "failed"
    case "flaky":
      return "flaky"
    case "skipped":
      return "skipped"
    default: {
      const results = Array.isArray(test?.results) ? test.results : []
      if (results.length === 0) return "skipped"
      const last = results[results.length - 1]
      if (last?.status === "passed") return "passed"
      if (last?.status === "skipped") return "skipped"
      return "failed"
    }
  }
}

function isSetupTest(spec, test) {
  return (
    test?.projectName === "setup" ||
    (typeof spec?.file === "string" && /\.setup\.[cm]?[jt]s$/.test(spec.file))
  )
}

export function walkFiles(dirPath, predicate) {
  if (!fs.existsSync(dirPath)) return []
  const matches = []
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    const full = path.join(dirPath, entry.name)
    if (entry.isDirectory()) {
      matches.push(...walkFiles(full, predicate))
    } else if (predicate(entry.name, full)) {
      matches.push(full)
    }
  }
  return matches.sort()
}

export function summarizePlaywrightReport(
  report,
  { shardIndex = 1, shardTotal = 1 } = {},
) {
  if (!report || typeof report !== "object" || Array.isArray(report)) {
    throw new Error(
      `Invalid Playwright JSON report for shard ${shardIndex}: expected an object`,
    )
  }
  if (!Array.isArray(report.suites) || report.suites.length === 0) {
    throw new Error(
      `Invalid Playwright JSON report for shard ${shardIndex}: missing or empty suites array`,
    )
  }

  const tests = emptyCounts()
  const setup = emptyCounts()

  function walkSuite(suite) {
    for (const spec of suite?.specs ?? []) {
      for (const test of spec?.tests ?? []) {
        const status = classifyTestStatus(test)
        if (isSetupTest(spec, test)) {
          setup[status] += 1
        } else {
          tests[status] += 1
        }
      }
    }
    for (const child of suite?.suites ?? []) {
      walkSuite(child)
    }
  }

  for (const suite of report.suites) {
    walkSuite(suite)
  }

  if (countTotal(tests) === 0) {
    const setupCount = countTotal(setup)
    throw new Error(
      setupCount > 0
        ? `Invalid Playwright JSON report for shard ${shardIndex}: contains ${setupCount} setup result(s) but zero browser test results`
        : `Invalid Playwright JSON report for shard ${shardIndex}: zero browser test results recorded`,
    )
  }

  return {
    shardIndex: Number(shardIndex),
    shardTotal: Number(shardTotal),
    tests,
    setup,
    totalIncludingSetup: {
      passed: tests.passed + setup.passed,
      failed: tests.failed + setup.failed,
      flaky: tests.flaky + setup.flaky,
      skipped: tests.skipped + setup.skipped,
    },
  }
}

export function validateSummaries({
  summaries,
  malformedFiles = [],
  expectedShards,
}) {
  const expected = Number(expectedShards)
  const summaryErrors = []
  const seen = new Map()
  const validEntries = []

  for (const file of malformedFiles) {
    summaryErrors.push(`Malformed summary report file: ${file}`)
  }

  for (const entry of summaries) {
    const index = entry?.shardIndex
    const total = entry?.shardTotal
    if (
      !Number.isInteger(index) ||
      !Number.isInteger(total) ||
      !isValidCounts(entry?.tests) ||
      !isValidCounts(entry?.setup)
    ) {
      summaryErrors.push(
        `Malformed summary payload for shard ${String(index ?? "unknown")}`,
      )
      continue
    }

    if (total !== expected) {
      summaryErrors.push(
        `Summary for shard ${index} reports shardTotal=${total}, expected ${expected}`,
      )
      continue
    }

    if (index < 1 || index > expected) {
      summaryErrors.push(
        `Summary shard index ${index} is out of expected range 1..${expected}`,
      )
      continue
    }

    if (seen.has(index)) {
      summaryErrors.push(`Duplicate summary report for shard ${index}`)
      continue
    }

    if (countTotal(entry.tests) === 0) {
      summaryErrors.push(
        `Summary for shard ${index} reports zero browser tests executed`,
      )
      continue
    }

    seen.set(index, entry)
    validEntries.push(entry)
  }

  const missingShards = []
  for (let i = 1; i <= expected; i += 1) {
    if (!seen.has(i)) {
      missingShards.push(i)
    }
  }
  if (missingShards.length > 0) {
    summaryErrors.push(
      `Missing summary report(s) for shard(s): ${missingShards.join(", ")}`,
    )
  }

  const sorted = [...validEntries].sort((a, b) => a.shardIndex - b.shardIndex)
  return {
    ok: summaryErrors.length === 0,
    validSummaries: sorted,
    missingShards,
    summaryErrors,
  }
}

export function buildMarkdownSummary({
  summaries,
  malformedFiles = [],
  expectedShards,
  blobCount,
}) {
  const expected = Number(expectedShards)
  const blobOk = blobCount >= expected
  const validation = validateSummaries({
    summaries,
    malformedFiles,
    expectedShards: expected,
  })
  const complete = blobOk && validation.ok

  const lines = [
    "### Playwright Test Results",
    "",
    `- **Report completeness:** ${complete ? "Complete" : "Incomplete"}`,
    `- **Blob reports found:** ${blobCount} / ${expected}`,
    `- **Valid summary reports found:** ${validation.validSummaries.length} / ${expected}`,
    "",
    "| Shard | Tests Passed | Tests Failed | Tests Flaky | Tests Skipped | Setup Passed | Setup Failed | Setup Flaky | Setup Skipped |",
    "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
  ]

  const totals = {
    tests: emptyCounts(),
    setup: emptyCounts(),
  }

  for (const entry of validation.validSummaries) {
    for (const key of STATUS_KEYS) {
      totals.tests[key] += entry.tests[key]
      totals.setup[key] += entry.setup[key]
    }
    lines.push(
      `| ${entry.shardIndex}/${entry.shardTotal} | ${entry.tests.passed} | ${entry.tests.failed} | ${entry.tests.flaky} | ${entry.tests.skipped} | ${entry.setup.passed} | ${entry.setup.failed} | ${entry.setup.flaky} | ${entry.setup.skipped} |`,
    )
  }

  if (validation.ok) {
    lines.push(
      `| **Total** | **${totals.tests.passed}** | **${totals.tests.failed}** | **${totals.tests.flaky}** | **${totals.tests.skipped}** | **${totals.setup.passed}** | **${totals.setup.failed}** | **${totals.setup.flaky}** | **${totals.setup.skipped}** |`,
    )
  } else {
    lines.push(
      `| **Incomplete (${validation.validSummaries.length}/${expected})** | — | — | — | — | — | — | — | — |`,
    )
  }

  const blobErrors = blobOk
    ? []
    : [
        `Missing blob report artifact(s): expected ${expected}, found ${blobCount}. Artifact/infrastructure failure (separate from browser test failures).`,
      ]

  const browserFailures = validation.validSummaries.reduce(
    (sum, entry) => sum + entry.tests.failed + entry.setup.failed,
    0,
  )

  if (blobErrors.length > 0 || validation.summaryErrors.length > 0) {
    lines.push("", "#### Incomplete evidence diagnostics")
    for (const err of blobErrors) {
      lines.push(`- **Blob artifact error:** ${err}`)
    }
    for (const err of validation.summaryErrors) {
      lines.push(`- **Summary report error:** ${err}`)
    }
  }

  return {
    markdown: lines.join("\n"),
    complete,
    blobOk,
    summaryOk: validation.ok,
    blobErrors,
    summaryErrors: validation.summaryErrors,
    browserFailures,
    totals: validation.ok ? totals : null,
  }
}

function parseArgs(argv) {
  const args = {}
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i]
    if (token.startsWith("--")) {
      const key = token.slice(2)
      const next = argv[i + 1]
      if (next && !next.startsWith("--")) {
        args[key] = next
        i += 1
      } else {
        args[key] = "true"
      }
    }
  }
  return args
}

function loadSummaryFiles(dirPath) {
  const files = walkFiles(dirPath, (name) => /^summary-\d+\.json$/.test(name))
  const summaries = []
  const malformedFiles = []
  for (const full of files) {
    try {
      summaries.push(JSON.parse(fs.readFileSync(full, "utf8")))
    } catch {
      malformedFiles.push(path.basename(full))
    }
  }
  return { summaries, malformedFiles }
}

function main() {
  const [command, ...rest] = process.argv.slice(2)
  const args = parseArgs(rest)

  if (command === "summarize") {
    const input = args.input
    const output = args.output
    const shardIndex = Number(args.shard ?? 1)
    const shardTotal = Number(args.total ?? 1)
    if (!input || !fs.existsSync(input)) {
      console.error(
        `[summary] Playwright JSON report not found at ${input ?? "(unset)"}`,
      )
      process.exitCode = 1
      return
    }
    let report
    try {
      report = JSON.parse(fs.readFileSync(input, "utf8"))
    } catch {
      console.error(`[summary] Malformed Playwright JSON report at ${input}`)
      process.exitCode = 1
      return
    }
    let summary
    try {
      summary = summarizePlaywrightReport(report, {
        shardIndex,
        shardTotal,
      })
    } catch (error) {
      const msg = error instanceof Error ? error.message : String(error)
      console.error(`[summary] ${msg}`)
      process.exitCode = 1
      return
    }
    if (output) {
      fs.mkdirSync(path.dirname(output), { recursive: true })
      fs.writeFileSync(output, `${JSON.stringify(summary, null, 2)}\n`)
    }
    console.log(
      `[summary] Shard ${summary.shardIndex}/${summary.shardTotal}: tests ${summary.tests.passed} passed, ${summary.tests.failed} failed, ${summary.tests.flaky} flaky, ${summary.tests.skipped} skipped | setup ${summary.setup.passed} passed, ${summary.setup.failed} failed, ${summary.setup.flaky} flaky, ${summary.setup.skipped} skipped`,
    )
    return
  }

  if (command === "table") {
    const expectedShards = Number(args["expected-shards"] ?? 4)
    const blobDir = args["blob-dir"] ?? "all-blob-reports"
    const summaryDir = args["summary-dir"] ?? "all-summary-reports"
    const blobCount = walkFiles(blobDir, (name) => name.endsWith(".zip")).length
    const { summaries, malformedFiles } = loadSummaryFiles(summaryDir)
    const result = buildMarkdownSummary({
      summaries,
      malformedFiles,
      expectedShards,
      blobCount,
    })
    console.log(result.markdown)

    if (process.env.GITHUB_STEP_SUMMARY) {
      fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${result.markdown}\n`)
    }

    if (!result.blobOk) {
      for (const err of result.blobErrors) {
        console.error(`::error::${err}`)
      }
      process.exitCode = 1
    }
    if (!result.summaryOk) {
      for (const err of result.summaryErrors) {
        console.error(`::error::Summary report error: ${err}`)
      }
      process.exitCode = 1
    }
    return
  }

  console.error(
    "Usage: summarize-playwright-results.mjs <summarize|table> [options]",
  )
  process.exitCode = 1
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  main()
}
