export interface StatusCounts {
  passed: number
  failed: number
  flaky: number
  skipped: number
}

export interface ShardSummary {
  shardIndex: number
  shardTotal: number
  tests: StatusCounts
  setup: StatusCounts
  totalIncludingSetup: StatusCounts
}

export interface SummaryValidationResult {
  ok: boolean
  validSummaries: ShardSummary[]
  missingShards: number[]
  summaryErrors: string[]
}

export interface MarkdownSummaryResult {
  markdown: string
  complete: boolean
  blobOk: boolean
  summaryOk: boolean
  blobErrors: string[]
  summaryErrors: string[]
  browserFailures: number
  totals: {
    tests: StatusCounts
    setup: StatusCounts
  } | null
}

export function walkFiles(
  dirPath: string,
  predicate: (name: string, fullPath: string) => boolean,
): string[]

export function summarizePlaywrightReport(
  report: unknown,
  options?: { shardIndex?: number; shardTotal?: number },
): ShardSummary

export function validateSummaries(options: {
  summaries: ShardSummary[]
  malformedFiles?: string[]
  expectedShards: number
}): SummaryValidationResult

export function buildMarkdownSummary(options: {
  summaries: ShardSummary[]
  malformedFiles?: string[]
  expectedShards: number
  blobCount: number
}): MarkdownSummaryResult
