import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Download, Printer } from "lucide-react"
import { useState } from "react"
import { ReportsService } from "@/client"
import { PageHeader } from "@/components/Common/PageHeader"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useCustomToast from "@/hooks/useCustomToast"

export const Route = createFileRoute("/_layout/reports")({
  component: ReportsPage,
  head: () => ({
    meta: [{ title: "Standard Agency Reports (T1–T8) - Insurance Agency" }],
  }),
})

type ReportKey = "t1" | "t2" | "t3" | "t4" | "t5" | "t6" | "t7" | "t8"

const REPORT_TABS: Array<{ key: ReportKey; label: string; title: string }> = [
  { key: "t1", label: "T1 Production", title: "T1 Business Production" },
  { key: "t2", label: "T2 Register", title: "T2 Active Policy Register" },
  { key: "t3", label: "T3 Ageing", title: "T3 Direct Premium Ageing" },
  { key: "t4", label: "T4 Payments", title: "T4 Direct Payment Register" },
  { key: "t5", label: "T5 Commissions", title: "T5 Commission Reconciliation" },
  { key: "t6", label: "T6 Renewals", title: "T6 Renewal Performance" },
  { key: "t7", label: "T7 Quotations", title: "T7 Quotation Conversion" },
  { key: "t8", label: "T8 Claims", title: "T8 Claims Register" },
]

function triggerCsvDownload(csvText: string, filename: string) {
  const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" })
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.setAttribute("download", filename)
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

function ReportsPage() {
  const { showErrorToast } = useCustomToast()
  const todayStr = new Date().toISOString().slice(0, 10)
  const yearStartStr = `${todayStr.slice(0, 4)}-01-01`

  const [activeReport, setActiveReport] = useState<ReportKey>("t1")
  const [asOfDate, setAsOfDate] = useState(todayStr)
  const [periodStart, setPeriodStart] = useState(yearStartStr)
  const [periodEnd, setPeriodEnd] = useState(todayStr)

  const { data: reportPayload, isLoading } = useQuery({
    queryKey: ["agency-report", activeReport, asOfDate, periodStart, periodEnd],
    queryFn: async () => {
      switch (activeReport) {
        case "t1":
          return (
            await ReportsService.readT1BusinessProduction({
              query: { period_start: periodStart, period_end: periodEnd },
            })
          ).data
        case "t2":
          return (
            await ReportsService.readT2PolicyRegister({
              query: { as_of: asOfDate },
            })
          ).data
        case "t3":
          return (
            await ReportsService.readT3PremiumAgeing({
              query: { as_of: asOfDate },
            })
          ).data
        case "t4":
          return (
            await ReportsService.readT4PaymentRegister({
              query: { as_of: asOfDate },
            })
          ).data
        case "t5":
          return (
            await ReportsService.readT5CommissionReconciliation({
              query: { as_of: asOfDate },
            })
          ).data
        case "t6":
          return (
            await ReportsService.readT6RenewalPerformance({
              query: { period_start: periodStart, period_end: periodEnd },
            })
          ).data
        case "t7":
          return (await ReportsService.readT7QuotationConversion()).data
        case "t8":
          return (await ReportsService.readT8ClaimsRegister()).data
      }
    },
  })

  const handleDownloadCsv = async () => {
    try {
      let csv = ""
      switch (activeReport) {
        case "t1":
          csv = String(
            (
              await ReportsService.exportT1BusinessProductionCsv({
                query: { period_start: periodStart, period_end: periodEnd },
              })
            ).data,
          )
          break
        case "t2":
          csv = String(
            (
              await ReportsService.exportT2PolicyRegisterCsv({
                query: { as_of: asOfDate },
              })
            ).data,
          )
          break
        case "t3":
          csv = String(
            (
              await ReportsService.exportT3PremiumAgeingCsv({
                query: { as_of: asOfDate },
              })
            ).data,
          )
          break
        case "t4":
          csv = String(
            (
              await ReportsService.exportT4PaymentRegisterCsv({
                query: { as_of: asOfDate },
              })
            ).data,
          )
          break
        case "t5":
          csv = String(
            (
              await ReportsService.exportT5CommissionReconciliationCsv({
                query: { as_of: asOfDate },
              })
            ).data,
          )
          break
        case "t6":
          csv = String(
            (
              await ReportsService.exportT6RenewalPerformanceCsv({
                query: { period_start: periodStart, period_end: periodEnd },
              })
            ).data,
          )
          break
        case "t7":
          csv = String(
            (await ReportsService.exportT7QuotationConversionCsv()).data,
          )
          break
        case "t8":
          csv = String((await ReportsService.exportT8ClaimsRegisterCsv()).data)
          break
      }
      triggerCsvDownload(csv, `${activeReport}_report_${asOfDate}.csv`)
    } catch {
      showErrorToast("Failed to export CSV report.")
    }
  }

  const rawObj = (reportPayload ?? {}) as Record<string, unknown>
  const rows = Array.isArray(rawObj.rows)
    ? (rawObj.rows as Array<Record<string, unknown>>)
    : []
  const columns = rows.length > 0 ? Object.keys(rows[0]) : []
  const summaryEntries = Object.entries(rawObj).filter(
    ([k, v]) =>
      k !== "rows" && (typeof v === "string" || typeof v === "number"),
  )

  return (
    <div className="flex flex-col gap-6 pb-12">
      <PageHeader
        eyebrow="Agency Management Reporting"
        title="Standard Reports (T1–T8)"
        subtitle="Audit-ready business production, policy register, ageing, settlements, commissions, renewals, quotations, and claims."
        actions={
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              className="gap-1.5"
              onClick={() => window.print()}
            >
              <Printer className="size-3.5" />
              Print
            </Button>
            <Button
              size="sm"
              className="gap-1.5"
              onClick={() => void handleDownloadCsv()}
            >
              <Download className="size-3.5" />
              Export Comma-Separated Spreadsheet (CSV)
            </Button>
          </div>
        }
      />

      <Tabs
        value={activeReport}
        onValueChange={(v) => setActiveReport(v as ReportKey)}
      >
        <TabsList
          variant="line"
          className="w-full overflow-x-auto justify-start border-b"
        >
          {REPORT_TABS.map((t) => (
            <TabsTrigger key={t.key} value={t.key} className="text-xs">
              {t.label}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>

      <div className="flex flex-wrap items-end gap-4 rounded-lg border p-3 bg-muted/20 text-xs">
        {(activeReport === "t2" ||
          activeReport === "t3" ||
          activeReport === "t4" ||
          activeReport === "t5") && (
          <div className="space-y-1">
            <Label className="text-xs">Historical Cutoff (As Of)</Label>
            <Input
              type="date"
              value={asOfDate}
              onChange={(e) => setAsOfDate(e.target.value)}
              className="h-8 w-40 text-xs font-mono"
            />
          </div>
        )}
        {(activeReport === "t1" ||
          activeReport === "t6" ||
          activeReport === "t7") && (
          <>
            <div className="space-y-1">
              <Label className="text-xs">Period Start</Label>
              <Input
                type="date"
                value={periodStart}
                onChange={(e) => setPeriodStart(e.target.value)}
                className="h-8 w-40 text-xs font-mono"
              />
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Period End</Label>
              <Input
                type="date"
                value={periodEnd}
                onChange={(e) => setPeriodEnd(e.target.value)}
                className="h-8 w-40 text-xs font-mono"
              />
            </div>
          </>
        )}
        <Badge variant="outline" className="font-mono">
          {rows.length} rows
        </Badge>
      </div>

      {summaryEntries.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {summaryEntries.map(([k, v]) => (
            <Card key={k}>
              <CardContent className="py-3">
                <div className="text-[11px] uppercase font-bold text-muted-foreground">
                  {k.replace(/_/g, " ")}
                </div>
                <div className="text-lg font-bold font-mono tabular-nums mt-0.5">
                  {String(v)}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">
            {REPORT_TABS.find((t) => t.key === activeReport)?.title}
          </CardTitle>
        </CardHeader>
        <CardContent>
          {isLoading ? (
            <p className="text-xs text-muted-foreground py-6 text-center">
              Loading report rows...
            </p>
          ) : rows.length === 0 ? (
            <p className="text-xs text-muted-foreground py-6 text-center">
              No records returned for the selected filters.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="border-b bg-muted/30">
                    {columns.map((col) => (
                      <th
                        key={col}
                        className="px-3 py-2 text-left font-bold uppercase tracking-wider text-muted-foreground whitespace-nowrap"
                      >
                        {col.replace(/_/g, " ")}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, idx) => (
                    <tr key={idx} className="border-b last:border-b-0">
                      {columns.map((col) => {
                        const val = row[col]
                        const isNumeric =
                          typeof val === "number" ||
                          /amount|premium|balance|earned|expected|paid|outstanding|reserve|settled/i.test(
                            col,
                          )
                        return (
                          <td
                            key={col}
                            className={`px-3 py-2 whitespace-nowrap ${
                              isNumeric
                                ? "font-mono tabular-nums text-right"
                                : ""
                            }`}
                          >
                            {val == null ? "unknown" : String(val)}
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
