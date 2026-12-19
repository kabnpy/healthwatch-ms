import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { CheckCircle2, FileText, RotateCcw } from "lucide-react"
import { useState } from "react"
import { type ApiError, InsurersService, SettlementsService } from "@/client"
import { CanonicalDocumentViewer } from "@/components/Documents/CanonicalDocumentViewer"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { useDocumentPdfExport } from "@/hooks/useDocumentJobs"
import { useDocuments } from "@/hooks/useDocuments"
import { usePolicies } from "@/hooks/usePolicies"
import { useRenewals } from "@/hooks/useRenewals"
import { formatCurrency } from "@/utils"
import { ConfirmCommission } from "./ConfirmCommission"

interface DirectSettlementAndCommissionTabProps {
  mode: "direct" | "commissions"
  clientMap: Map<string, string>
}

function RenewalReceiptPicker({
  clientId,
  insurerId,
  onChange,
}: {
  clientId: string
  insurerId: string
  onChange: (id: string) => void
}) {
  const [policyId, setPolicyId] = useState("")
  const [renewalId, setRenewalId] = useState("")
  const { data: policies } = usePolicies(clientId)
  const { data: renewals } = useRenewals(policyId || undefined)
  const { data: documents } = useDocuments(renewalId, "Renewal")
  return (
    <div className="col-span-full grid gap-2">
      <label>
        Renewal payment
        <select
          className="w-full rounded border bg-background p-2"
          value={policyId}
          onChange={(e) => {
            setPolicyId(e.target.value)
            setRenewalId("")
            onChange("")
          }}
        >
          <option value="">No renewal selected</option>
          {policies?.data
            .filter((p) => p.product?.insurer_id === insurerId)
            .map((p) => (
              <option key={p.id} value={p.id}>
                {p.policy_number}
              </option>
            ))}
        </select>
      </label>
      {policyId && (
        <select
          aria-label="Renewal period"
          className="rounded border bg-background p-2"
          value={renewalId}
          onChange={(e) => {
            setRenewalId(e.target.value)
            onChange("")
          }}
        >
          <option value="">Select renewal period</option>
          {renewals?.data
            .filter(
              (r) =>
                r.policy_id === policyId &&
                r.status !== "completed" &&
                r.status !== "cancelled",
            )
            .map((r) => (
              <option key={r.id} value={r.id}>
                {r.renewal_period_start} – {r.renewal_period_end}
              </option>
            ))}
        </select>
      )}
      {renewalId && (
        <select
          key={renewalId}
          aria-label="Verified insurer receipt"
          className="rounded border bg-background p-2"
          onChange={(e) => onChange(e.target.value)}
        >
          <option value="">Select the insurer receipt on file</option>
          {documents?.data
            .filter((d) => d.document_type === "insurer_receipt")
            .map((d) => (
              <option key={d.id} value={d.id}>
                {String(
                  d.doc_metadata?.filename ?? d.file_path.split("/").pop(),
                )}
              </option>
            ))}
        </select>
      )}
    </div>
  )
}

export function DirectSettlementAndCommissionTab({
  mode,
  clientMap,
}: DirectSettlementAndCommissionTabProps) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { exportPdf, isExporting } = useDocumentPdfExport()
  const todayStr = new Date().toISOString().slice(0, 10)

  const [docPreview, setDocPreview] = useState<{
    type: "credit_note" | "settlement_confirmation"
    id: string
    title: string
  } | null>(null)

  const [rcpClientId, setRcpClientId] = useState("")
  const [rcpInsurerId, setRcpInsurerId] = useState("")
  const [receiptEvidence, setReceiptEvidence] = useState("")
  const [rcpRef, setRcpRef] = useState("")
  const [rcpAmount, setRcpAmount] = useState("25000.00")

  const [allocReceiptId, setAllocReceiptId] = useState("")
  const [allocObligationId, setAllocObligationId] = useState("")
  const [allocAmount, setAllocAmount] = useState("25000.00")

  const [cnObligationId, setCnObligationId] = useState("")
  const [cnAmount, setCnAmount] = useState("2500.00")
  const [cnReason, setCnReason] = useState(
    "Endorsement return / No-claim discount",
  )

  const [commInsurerId, setCommInsurerId] = useState("")
  const [commRef, setCommRef] = useState("")
  const [commAmount, setCommAmount] = useState("10000.00")
  const [commReceiptId, setCommReceiptId] = useState("")
  const [commEntitlementId, setCommEntitlementId] = useState("")
  const [commAllocAmount, setCommAllocAmount] = useState("10000.00")

  const { data: insurersData } = useQuery({
    queryKey: ["insurers-settlements"],
    queryFn: async () =>
      (await InsurersService.readInsurers({ query: { skip: 0, limit: 100 } }))
        .data,
  })

  const { data: obligationsData } = useQuery({
    queryKey: ["direct-obligations"],
    queryFn: async () =>
      (await SettlementsService.listPremiumObligations()).data,
    enabled: mode === "direct",
  })

  const { data: directReceiptsData } = useQuery({
    queryKey: ["direct-receipts"],
    queryFn: async () =>
      (await SettlementsService.listDirectSettlementReceipts()).data,
    enabled: mode === "direct",
  })

  const { data: entitlementsData } = useQuery({
    queryKey: ["commission-entitlements"],
    queryFn: async () =>
      (await SettlementsService.listCommissionEntitlements()).data,
    enabled: mode === "commissions",
  })

  const { data: commReceiptsData } = useQuery({
    queryKey: ["commission-receipts"],
    queryFn: async () =>
      (await SettlementsService.listCommissionReceipts()).data,
    enabled: mode === "commissions",
  })

  const recordDirectMutation = useMutation({
    mutationFn: async () =>
      (
        await SettlementsService.recordDirectSettlementReceipt({
          body: {
            client_id: rcpClientId,
            insurer_id: rcpInsurerId,
            reference: rcpRef.trim(),
            evidence_document_id: receiptEvidence || null,
            payment_date: todayStr,
            amount: rcpAmount,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["direct-receipts"] })
      setRcpRef("")
      setRcpClientId("")
      setReceiptEvidence("")
      showSuccessToast(
        "Direct insurer payment recorded (zero agency cash impact).",
      )
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail || "Record failed",
      ),
  })

  const allocateDirectMutation = useMutation({
    mutationFn: async () =>
      (
        await SettlementsService.allocateDirectSettlement({
          body: {
            receipt_id: allocReceiptId,
            obligation_id: allocObligationId,
            amount: allocAmount,
            allocation_date: todayStr,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["direct-receipts"] })
      queryClient.invalidateQueries({ queryKey: ["direct-obligations"] })
      showSuccessToast("Direct settlement allocated.")
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Allocation failed",
      ),
  })

  const reverseDirectMutation = useMutation({
    mutationFn: async (receiptId: string) =>
      (
        await SettlementsService.reverseDirectSettlement({
          path: { receipt_id: receiptId },
          body: {
            effective_date: todayStr,
            reason: "Dishonoured / insurer reversal",
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["direct-receipts"] })
      queryClient.invalidateQueries({ queryKey: ["direct-obligations"] })
      showSuccessToast("Reversal entry posted preserving audit trail.")
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Reversal failed",
      ),
  })

  const creditNoteMutation = useMutation({
    mutationFn: async () =>
      (
        await SettlementsService.recordPremiumAdjustment({
          body: {
            obligation_id: cnObligationId,
            adjustment_type: "credit_note",
            effective_date: todayStr,
            amount: cnAmount,
            reason: cnReason.trim(),
          },
        })
      ).data,
    onSuccess: (adj) => {
      queryClient.invalidateQueries({ queryKey: ["direct-obligations"] })
      showSuccessToast("Credit Note issued against obligation.")
      setDocPreview({
        type: "credit_note",
        id: adj.id,
        title: `Credit Note ${adj.document_number || ""}`.trim(),
      })
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to post credit note",
      ),
  })

  const recordCommReceiptMutation = useMutation({
    mutationFn: async () =>
      (
        await SettlementsService.recordCommissionReceipt({
          body: {
            insurer_id: commInsurerId,
            reference: commRef.trim(),
            receipt_date: todayStr,
            amount_received: commAmount,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["commission-receipts"] })
      setCommRef("")
      showSuccessToast("Insurer commission receipt logged.")
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail || "Record failed",
      ),
  })

  const allocateCommMutation = useMutation({
    mutationFn: async () =>
      (
        await SettlementsService.allocateCommissionReceipt({
          body: {
            receipt_id: commReceiptId,
            entitlement_id: commEntitlementId,
            allocated_amount: commAllocAmount,
            allocation_date: todayStr,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["commission-receipts"] })
      queryClient.invalidateQueries({ queryKey: ["commission-entitlements"] })
      showSuccessToast("Commission receipt allocated to entitlement.")
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Allocation failed",
      ),
  })

  const insurers = insurersData?.data ?? []
  const clientsList = Array.from(clientMap.entries())

  if (mode === "direct") {
    const obligations = obligationsData ?? []
    const receipts = directReceiptsData ?? []

    return (
      <div className="space-y-6 text-xs">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card>
            <CardHeader>
              <CardTitle className="text-sm">
                Record Direct Insurer Receipt
              </CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <Select
                value={rcpClientId}
                onValueChange={(v) => {
                  setRcpClientId(v ?? "")
                  setReceiptEvidence("")
                }}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue placeholder="Client..." />
                </SelectTrigger>
                <SelectContent>
                  {clientsList.map(([id, name]) => (
                    <SelectItem key={id} value={id}>
                      {name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select
                value={rcpInsurerId}
                onValueChange={(v) => {
                  setRcpInsurerId(v ?? "")
                  setReceiptEvidence("")
                }}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue placeholder="Insurer..." />
                </SelectTrigger>
                <SelectContent>
                  {insurers.map((i) => (
                    <SelectItem key={i.id} value={i.id}>
                      {i.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {rcpClientId && rcpInsurerId && (
                <RenewalReceiptPicker
                  key={rcpClientId + rcpInsurerId}
                  clientId={rcpClientId}
                  insurerId={rcpInsurerId}
                  onChange={setReceiptEvidence}
                />
              )}
              <Input
                value={rcpRef}
                onChange={(e) => setRcpRef(e.target.value)}
                placeholder="Insurer EFT / M-Pesa Ref"
                className="h-8 text-xs font-mono"
              />
              <div className="flex items-center gap-2">
                <Input
                  value={rcpAmount}
                  onChange={(e) => setRcpAmount(e.target.value)}
                  className="h-8 text-xs font-mono text-right"
                  placeholder="Amount KES"
                />
                <Button
                  type="button"
                  size="sm"
                  className="h-8 shrink-0"
                  disabled={!rcpClientId || !rcpInsurerId || !rcpRef.trim()}
                  onClick={() => recordDirectMutation.mutate()}
                >
                  Record
                </Button>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm">
                Allocate Direct Receipt / Issue Credit Note
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <Select
                  value={allocReceiptId}
                  onValueChange={(v) => setAllocReceiptId(v ?? "")}
                >
                  <SelectTrigger className="h-8 text-xs">
                    <SelectValue placeholder="Receipt..." />
                  </SelectTrigger>
                  <SelectContent>
                    {receipts.map((r) => (
                      <SelectItem key={r.id} value={r.id}>
                        {r.reference} ({formatCurrency(Number(r.amount))})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Select
                  value={allocObligationId}
                  onValueChange={(v) => setAllocObligationId(v ?? "")}
                >
                  <SelectTrigger className="h-8 text-xs">
                    <SelectValue placeholder="Obligation..." />
                  </SelectTrigger>
                  <SelectContent>
                    {obligations.map((o) => (
                      <SelectItem key={o.id} value={o.id}>
                        {o.reference_number} ({formatCurrency(Number(o.amount))}
                        )
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <div className="flex items-center gap-2">
                  <Input
                    value={allocAmount}
                    onChange={(e) => setAllocAmount(e.target.value)}
                    className="h-8 text-xs font-mono text-right"
                  />
                  <Button
                    type="button"
                    size="sm"
                    className="h-8 shrink-0"
                    disabled={!allocReceiptId || !allocObligationId}
                    onClick={() => allocateDirectMutation.mutate()}
                  >
                    Allocate
                  </Button>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-2 border-t">
                <Select
                  value={cnObligationId}
                  onValueChange={(v) => setCnObligationId(v ?? "")}
                >
                  <SelectTrigger className="h-8 text-xs">
                    <SelectValue placeholder="Credit Note Obligation..." />
                  </SelectTrigger>
                  <SelectContent>
                    {obligations.map((o) => (
                      <SelectItem key={o.id} value={o.id}>
                        {o.reference_number}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Input
                  value={cnReason}
                  onChange={(e) => setCnReason(e.target.value)}
                  placeholder="Credit reason"
                  className="h-8 text-xs"
                />
                <div className="flex items-center gap-2">
                  <Input
                    value={cnAmount}
                    onChange={(e) => setCnAmount(e.target.value)}
                    className="h-8 text-xs font-mono text-right"
                  />
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-8 shrink-0"
                    disabled={!cnObligationId}
                    onClick={() => creditNoteMutation.mutate()}
                  >
                    Issue CN
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">
              Direct Settlement Receipts ({receipts.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {receipts.map((r) => (
              <div
                key={r.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold">{r.reference}</span>
                    <Badge variant="outline">{r.payment_date}</Badge>
                    <span>{clientMap.get(r.client_id) || r.client_id}</span>
                  </div>
                  <div className="text-muted-foreground font-mono tabular-nums">
                    Direct Insurer Total: {formatCurrency(Number(r.amount))} ·
                    Agency Cash Impact:{" "}
                    {formatCurrency(Number(r.agency_cash_impact ?? 0))}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-7 text-xs gap-1"
                    onClick={() =>
                      setDocPreview({
                        type: "settlement_confirmation",
                        id: r.id,
                        title: `Settlement Confirmation ${r.reference}`,
                      })
                    }
                  >
                    <FileText className="size-3" />
                    Confirmation A4
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="h-7 text-xs gap-1 text-destructive"
                    onClick={() => reverseDirectMutation.mutate(r.id)}
                  >
                    <RotateCcw className="size-3" />
                    Reverse
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>

        {docPreview && (
          <Dialog
            open={Boolean(docPreview)}
            onOpenChange={(o) => !o && setDocPreview(null)}
          >
            <DialogContent className="sm:max-w-4xl max-h-[90vh] overflow-y-auto">
              <DialogHeader>
                <DialogTitle>{docPreview.title}</DialogTitle>
              </DialogHeader>
              <CanonicalDocumentViewer
                resourceType={docPreview.type}
                resourceId={docPreview.id}
                title={docPreview.title}
                onDownloadPdf={() =>
                  exportPdf({
                    resource_type: docPreview.type,
                    resource_id: docPreview.id,
                  })
                }
                isDownloadingPdf={isExporting}
              />
            </DialogContent>
          </Dialog>
        )}
      </div>
    )
  }

  const entitlements = entitlementsData ?? []
  const commReceipts = commReceiptsData ?? []

  return (
    <div className="space-y-6 text-xs">
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">
              Record Insurer Commission Receipt
            </CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <Select
              value={commInsurerId}
              onValueChange={(v) => setCommInsurerId(v ?? "")}
            >
              <SelectTrigger className="h-8 text-xs">
                <SelectValue placeholder="Insurer..." />
              </SelectTrigger>
              <SelectContent>
                {insurers.map((i) => (
                  <SelectItem key={i.id} value={i.id}>
                    {i.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Input
              value={commRef}
              onChange={(e) => setCommRef(e.target.value)}
              placeholder="Remittance Ref"
              className="h-8 text-xs font-mono"
            />
            <div className="flex items-center gap-2">
              <Input
                value={commAmount}
                onChange={(e) => setCommAmount(e.target.value)}
                className="h-8 text-xs font-mono text-right"
              />
              <Button
                type="button"
                size="sm"
                className="h-8 shrink-0"
                disabled={!commInsurerId || !commRef.trim()}
                onClick={() => recordCommReceiptMutation.mutate()}
              >
                Log
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm">
              Reconcile Commission Receipt to Entitlement
            </CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <Select
              value={commReceiptId}
              onValueChange={(v) => setCommReceiptId(v ?? "")}
            >
              <SelectTrigger className="h-8 text-xs">
                <SelectValue placeholder="Commission Receipt..." />
              </SelectTrigger>
              <SelectContent>
                {commReceipts.map((r) => (
                  <SelectItem key={r.id} value={r.id}>
                    {r.reference} ({formatCurrency(Number(r.amount_received))})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Select
              value={commEntitlementId}
              onValueChange={(v) => setCommEntitlementId(v ?? "")}
            >
              <SelectTrigger className="h-8 text-xs">
                <SelectValue placeholder="Entitlement..." />
              </SelectTrigger>
              <SelectContent>
                {entitlements.map((e) => (
                  <SelectItem key={e.id} value={e.id}>
                    {e.endorsement_id
                      ? `Endorsement ${e.endorsement_id}`
                      : `Policy ${e.policy_id}`}{" "}
                    · Earned: {formatCurrency(Number(e.earned_amount ?? 0))}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <div className="flex items-center gap-2">
              <Input
                value={commAllocAmount}
                onChange={(e) => setCommAllocAmount(e.target.value)}
                className="h-8 text-xs font-mono text-right"
              />
              <Button
                type="button"
                size="sm"
                className="h-8 shrink-0 gap-1"
                disabled={!commReceiptId || !commEntitlementId}
                onClick={() => allocateCommMutation.mutate()}
              >
                <CheckCircle2 className="size-3" />
                Reconcile
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">
            Commission Entitlements ({entitlements.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {entitlements.map((e) => (
            <div
              key={e.id}
              className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3"
            >
              <div>
                <div className="font-mono font-bold">
                  Rate: {e.rate_percent}% ({e.earning_condition})
                </div>
                <div className="text-muted-foreground">
                  Base: {e.calculation_base} · Policy: {e.policy_id}
                  {e.endorsement_id && (
                    <div>Endorsement {e.endorsement_id}</div>
                  )}
                </div>
              </div>
              <div className="text-right font-mono tabular-nums">
                <div>
                  Expected: {formatCurrency(Number(e.expected_amount ?? 0))}
                </div>
                <div className="text-emerald-600 dark:text-emerald-400">
                  Earned: {formatCurrency(Number(e.earned_amount ?? 0))} · WHT:{" "}
                  {formatCurrency(Number(e.withholding_tax ?? 0))}
                </div>
              </div>
              {e.earning_condition === "on_insurer_confirmation" &&
                !e.earned_date && (
                  <ConfirmCommission id={e.id} policyId={e.policy_id} />
                )}
              {e.confirmation_reference && (
                <p>
                  Confirmed {e.earned_date} · {e.confirmation_reference}
                </p>
              )}
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  )
}
