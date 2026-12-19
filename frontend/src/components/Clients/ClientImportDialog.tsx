import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Upload } from "lucide-react"
import { useState } from "react"
import {
  type ClientImportPreviewResult,
  type ClientImportRow,
  ClientsService,
} from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import useCustomToast from "@/hooks/useCustomToast"

function parseCsvLines(csvText: string): ClientImportRow[] {
  const lines = csvText
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean)
  if (lines.length === 0) return []

  const splitRow = (line: string) =>
    line.split(",").map((cell) => cell.trim().replace(/^"|"$/g, ""))

  const firstCells = splitRow(lines[0]).map((h) => h.toLowerCase())
  const hasHeader =
    firstCells.includes("name") ||
    firstCells.includes("phone") ||
    firstCells.includes("kra_pin") ||
    firstCells.includes("source_reference")

  const headers = hasHeader
    ? firstCells
    : ["source_reference", "client_type", "name", "kra_pin", "phone", "email"]
  const dataLines = hasHeader ? lines.slice(1) : lines

  return dataLines.map((line) => {
    const cells = splitRow(line)
    const rowObj: Record<string, string> = {}
    headers.forEach((h, idx) => {
      if (cells[idx] !== undefined && cells[idx] !== "") {
        rowObj[h] = cells[idx]
      }
    })
    return {
      source_reference: rowObj.source_reference || null,
      client_type: rowObj.client_type || "Individual",
      name: rowObj.name || null,
      kra_pin: rowObj.kra_pin || null,
      phone: rowObj.phone || null,
      email: rowObj.email || null,
      physical_address: rowObj.physical_address || null,
      enquiry_purpose: rowObj.enquiry_purpose || null,
    }
  })
}

export function ClientImportDialog() {
  const [open, setOpen] = useState(false)
  const [csvText, setCsvText] = useState(
    "source_reference,client_type,name,kra_pin,phone,email\nIMP-001,Individual,Wanjiku Mwangi,A001234567B,0712345678,wanjiku@example.com",
  )
  const [parsedRows, setParsedRows] = useState<ClientImportRow[]>([])
  const [preview, setPreview] = useState<ClientImportPreviewResult | null>(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const previewMutation = useMutation({
    mutationFn: async (rows: ClientImportRow[]) =>
      (await ClientsService.previewClientImport({ body: rows })).data,
    onSuccess: (res) => {
      setPreview(res)
    },
    onError: (err: Error) => {
      showErrorToast(err.message || "Preview failed")
    },
  })

  const commitMutation = useMutation({
    mutationFn: async (rows: ClientImportRow[]) =>
      (await ClientsService.commitClientImport({ body: rows })).data,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["clients"] })
      showSuccessToast(
        `Imported ${res.created_count} new clients (${res.matched_existing_count} matched existing, ${res.skipped_count} skipped).`,
      )
      setPreview(null)
      setOpen(false)
    },
    onError: (err: Error) => {
      showErrorToast(err.message || "Commit failed")
    },
  })

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    const content = await file.text()
    setCsvText(content)
    setPreview(null)
  }

  const handlePreview = () => {
    const rows = parseCsvLines(csvText)
    setParsedRows(rows)
    if (rows.length === 0) {
      showErrorToast("Enter at least one CSV row to preview.")
      return
    }
    previewMutation.mutate(rows)
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        render={
          <Button variant="outline" className="gap-2 cursor-pointer">
            <Upload className="size-4" />
            Import Clients
          </Button>
        }
      />
      <DialogContent className="sm:max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Batch Client Import</DialogTitle>
          <DialogDescription>
            Validate rows, inspect duplicate candidates, and commit idempotently
            without auto-verifying KYC.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="client-csv-upload">
              Upload CSV File (optional)
            </Label>
            <Input
              id="client-csv-upload"
              type="file"
              accept=".csv,text/csv"
              onChange={handleFileUpload}
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="client-csv-text">CSV Rows</Label>
            <Textarea
              id="client-csv-text"
              rows={6}
              className="font-mono text-xs"
              value={csvText}
              onChange={(e) => {
                setCsvText(e.target.value)
                setPreview(null)
              }}
            />
          </div>

          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="secondary"
              onClick={handlePreview}
              disabled={previewMutation.isPending}
            >
              {previewMutation.isPending ? "Validating..." : "Preview Import"}
            </Button>
            {preview && (
              <Button
                type="button"
                onClick={() => commitMutation.mutate(parsedRows)}
                disabled={commitMutation.isPending || preview.malformed > 0}
              >
                {commitMutation.isPending
                  ? "Committing..."
                  : `Commit ${preview.valid_new + preview.exact_matches} Valid Rows`}
              </Button>
            )}
          </div>

          {preview && (
            <div className="space-y-3 rounded-lg border p-3 text-xs">
              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">Total: {preview.total_rows}</Badge>
                <Badge variant="default">New: {preview.valid_new}</Badge>
                <Badge variant="secondary">
                  Exact Matches: {preview.exact_matches}
                </Badge>
                <Badge variant="outline">
                  Possible Duplicates: {preview.possible_duplicates}
                </Badge>
                {preview.malformed > 0 && (
                  <Badge variant="destructive">
                    Malformed: {preview.malformed}
                  </Badge>
                )}
              </div>
              <div className="max-h-48 overflow-y-auto space-y-1.5">
                {preview.rows.map((r) => (
                  <div
                    key={r.row_index}
                    className="flex items-center justify-between border-b pb-1 last:border-b-0"
                  >
                    <div>
                      <span className="font-mono text-muted-foreground mr-2">
                        #{r.row_index + 1}
                      </span>
                      <span className="font-medium">{r.name || "Unnamed"}</span>
                      {r.errors && r.errors.length > 0 && (
                        <span className="ml-2 text-destructive">
                          ({r.errors.join("; ")})
                        </span>
                      )}
                    </div>
                    <Badge variant="outline">{r.status}</Badge>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
