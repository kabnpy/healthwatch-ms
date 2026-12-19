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

export function summarizePlaywrightReport(
  report: unknown,
  options?: { shardIndex?: number; shardTotal?: number },
): ShardSummary

export function buildMarkdownSummary(options: {
  summaries: ShardSummary[]
  expectedShards: number
  blobCount: number
}): string
