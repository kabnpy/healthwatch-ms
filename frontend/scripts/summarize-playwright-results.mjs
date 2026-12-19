import fs from "node:fs"
import path from "node:path"
import { pathToFileURL } from "node:url"

function emptyCounts() {
  return {
    passed: 0,
    failed: 0,
    flaky: 0,
    skipped: 0,
  }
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

export function summarizePlaywrightReport(
  report,
  { shardIndex = 1, shardTotal = 1 } = {},
) {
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

  for (const suite of report?.suites ?? []) {
    walkSuite(suite)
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

export function buildMarkdownSummary({ summaries, expectedShards, blobCount }) {
  const sorted = [...summaries].sort((a, b) => a.shardIndex - b.shardIndex)
  const totals = {
    tests: emptyCounts(),
    setup: emptyCounts(),
  }

  const lines = [
    "### Playwright Test Results",
    "",
    `- **Blob reports found:** ${blobCount} / ${expectedShards}`,
    `- **Summary reports found:** ${sorted.length} / ${expectedShards}`,
    "",
    "| Shard | Tests Passed | Failed | Flaky | Skipped | Setup Passed | Setup Failed |",
    "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
  ]

  for (const entry of sorted) {
    for (const key of ["passed", "failed", "flaky", "skipped"]) {
      totals.tests[key] += entry.tests[key]
      totals.setup[key] += entry.setup[key]
    }
    lines.push(
      `| ${entry.shardIndex}/${entry.shardTotal} | ${entry.tests.passed} | ${entry.tests.failed} | ${entry.tests.flaky} | ${entry.tests.skipped} | ${entry.setup.passed} | ${entry.setup.failed} |`,
    )
  }

  lines.push(
    `| **Total** | **${totals.tests.passed}** | **${totals.tests.failed}** | **${totals.tests.flaky}** | **${totals.tests.skipped}** | **${totals.setup.passed}** | **${totals.setup.failed}** |`,
  )

  return lines.join("\n")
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

function countZipFiles(dirPath) {
  if (!fs.existsSync(dirPath)) return 0
  let count = 0
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    const full = path.join(dirPath, entry.name)
    if (entry.isDirectory()) {
      count += countZipFiles(full)
    } else if (entry.name.endsWith(".zip")) {
      count += 1
    }
  }
  return count
}

function collectSummaryFiles(dirPath) {
  if (!fs.existsSync(dirPath)) return []
  const results = []
  for (const entry of fs.readdirSync(dirPath, { withFileTypes: true })) {
    const full = path.join(dirPath, entry.name)
    if (entry.isDirectory()) {
      results.push(...collectSummaryFiles(full))
    } else if (/^summary-\d+\.json$/.test(entry.name)) {
      results.push(JSON.parse(fs.readFileSync(full, "utf8")))
    }
  }
  return results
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
    const report = JSON.parse(fs.readFileSync(input, "utf8"))
    const summary = summarizePlaywrightReport(report, {
      shardIndex,
      shardTotal,
    })
    if (output) {
      fs.mkdirSync(path.dirname(output), { recursive: true })
      fs.writeFileSync(output, `${JSON.stringify(summary, null, 2)}\n`)
    }
    console.log(
      `[summary] Shard ${summary.shardIndex}/${summary.shardTotal}: tests ${summary.tests.passed} passed, ${summary.tests.failed} failed, ${summary.tests.flaky} flaky, ${summary.tests.skipped} skipped (setup ${summary.setup.passed} passed, ${summary.setup.failed} failed)`,
    )
    return
  }

  if (command === "table") {
    const expectedShards = Number(args["expected-shards"] ?? 4)
    const blobDir = args["blob-dir"] ?? "all-blob-reports"
    const summaryDir = args["summary-dir"] ?? "all-summary-reports"
    const blobCount = countZipFiles(blobDir)
    const summaries = collectSummaryFiles(summaryDir)
    const markdown = buildMarkdownSummary({
      summaries,
      expectedShards,
      blobCount,
    })
    console.log(markdown)

    if (process.env.GITHUB_STEP_SUMMARY) {
      fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${markdown}\n`)
    }

    if (blobCount < expectedShards) {
      const msg = `Missing blob report artifact(s): expected ${expectedShards}, found ${blobCount} in ${blobDir}. This is an artifact/infrastructure failure, not necessarily a browser test failure.`
      console.error(`::error::${msg}`)
      if (process.env.GITHUB_STEP_SUMMARY) {
        fs.appendFileSync(
          process.env.GITHUB_STEP_SUMMARY,
          `\n> **Error:** ${msg}\n`,
        )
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
