import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { CheckCircle2, FileText, Plus, Send } from "lucide-react"
import { useState } from "react"
import {
  type ApiError,
  InsurersService,
  ProductsService,
  type QuotationSourceType,
  QuotationsService,
} from "@/client"
import { PageHeader } from "@/components/Common/PageHeader"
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
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useClients } from "@/hooks/useClients"
import useCustomToast from "@/hooks/useCustomToast"
import { useDocumentPdfExport } from "@/hooks/useDocumentJobs"
import { useUploadDocument } from "@/hooks/useDocuments"
import { formatCurrency } from "@/utils"

export const Route = createFileRoute("/_layout/quotations")({
  component: QuotationsPage,
  head: () => ({
    meta: [{ title: "Quotations & Placements - Insurance Agency" }],
  }),
})

function QuotationsPage() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { data: clientsData } = useClients(0, 200)
  const { exportPdf, isExporting } = useDocumentPdfExport()

  const todayStr = new Date().toISOString().slice(0, 10)
  const [selectedOppId, setSelectedOppId] = useState<string>("")
  const [previewRevId, setPreviewRevId] = useState<string | null>(null)

  const [oppClientId, setOppClientId] = useState("")
  const [oppTitle, setOppTitle] = useState("")

  const [revSourceType, setRevSourceType] = useState<QuotationSourceType>(
    "external_carrier_offer",
  )
  const [revInsurerId, setRevInsurerId] = useState("")
  const [revProductId, setRevProductId] = useState("")
  const [revTotalPremium, setRevTotalPremium] = useState("45000.00")
  const [revSumInsured, setRevSumInsured] = useState("1500000.00")
  const [revValidUntil, setRevValidUntil] = useState("2026-12-31")

  const [directClientId, setDirectClientId] = useState("")
  const [directProductId, setDirectProductId] = useState("")
  const [directStart, setDirectStart] = useState(todayStr)
  const [directEnd, setDirectEnd] = useState("2027-12-17")
  const [directTotal, setDirectTotal] = useState("65000.00")

  const upload = useUploadDocument()
  const [schedules, setSchedules] = useState<Record<string, string>>({})
  const [instruction, setInstruction] = useState("")
  const [carrierPolicyNo, setCarrierPolicyNo] = useState("")

  const { data: oppsData } = useQuery({
    queryKey: ["quotation-opportunities"],
    queryFn: async () =>
      (await QuotationsService.listQuotationOpportunities()).data,
  })

  const { data: revisionsData } = useQuery({
    queryKey: ["quotation-revisions", selectedOppId],
    queryFn: async () =>
      (
        await QuotationsService.readQuotationRevisions({
          path: { opportunity_id: selectedOppId },
        })
      ).data,
    enabled: Boolean(selectedOppId),
  })

  const { data: placementsData } = useQuery({
    queryKey: ["placements"],
    queryFn: async () => (await QuotationsService.listPlacements()).data,
  })

  const { data: insurersData } = useQuery({
    queryKey: ["insurers-all"],
    queryFn: async () =>
      (await InsurersService.readInsurers({ query: { skip: 0, limit: 100 } }))
        .data,
  })

  const { data: productsData } = useQuery({
    queryKey: ["products-all"],
    queryFn: async () =>
      (await ProductsService.readProducts({ query: { skip: 0, limit: 200 } }))
        .data,
  })

  const createOppMutation = useMutation({
    mutationFn: async () =>
      (
        await QuotationsService.createQuotationOpportunity({
          body: { client_id: oppClientId, title: oppTitle.trim() },
        })
      ).data,
    onSuccess: (opp) => {
      queryClient.invalidateQueries({ queryKey: ["quotation-opportunities"] })
      setSelectedOppId(opp.id)
      setOppTitle("")
      showSuccessToast(
        `Quotation opportunity ${opp.opportunity_number} created.`,
      )
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail || "Create failed",
      ),
  })

  const addRevMutation = useMutation({
    mutationFn: async () =>
      (
        await QuotationsService.addQuotationRevision({
          path: { opportunity_id: selectedOppId },
          body: {
            source_type: revSourceType,
            insurer_id: revInsurerId,
            product_id: revProductId,
            sum_insured: revSumInsured,
            total_premium: revTotalPremium,
            is_inclusive_external: true,
            valid_until: revValidUntil,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["quotation-revisions", selectedOppId],
      })
      showSuccessToast("Quotation revision recorded.")
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Revision failed",
      ),
  })

  const acceptRevMutation = useMutation({
    mutationFn: async (revId: string) =>
      (
        await QuotationsService.acceptQuotationRevision({
          path: { opportunity_id: selectedOppId, revision_id: revId },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["quotation-opportunities"] })
      queryClient.invalidateQueries({
        queryKey: ["quotation-revisions", selectedOppId],
      })
      showSuccessToast("Revision accepted and locked.")
    },
  })

  const convertMutation = useMutation({
    mutationFn: async (oppId: string) =>
      (
        await QuotationsService.convertQuotationToPlacement({
          path: { opportunity_id: oppId },
          body: { coverage_start: directStart, coverage_end: directEnd },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["quotation-opportunities"] })
      queryClient.invalidateQueries({ queryKey: ["placements"] })
      showSuccessToast("Converted accepted quotation to placement request.")
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail || "Convert failed",
      ),
  })

  const createDirectMutation = useMutation({
    mutationFn: async () =>
      (
        await QuotationsService.createDirectPlacement({
          body: {
            client_id: directClientId,
            product_id: directProductId,
            coverage_start: directStart,
            coverage_end: directEnd,
            total_premium: directTotal,
            client_instruction_note: instruction.trim(),
            is_inclusive_external: true,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["placements"] })
      showSuccessToast("Direct placement request opened (excluded from T7).")
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Placement failed",
      ),
  })

  const submitPlacementMutation = useMutation({
    mutationFn: async (placementId: string) =>
      (
        await QuotationsService.submitPlacement({
          path: { placement_id: placementId },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["placements"] })
      showSuccessToast("Placement submitted to insurer.")
    },
  })

  const confirmPlacementMutation = useMutation({
    mutationFn: async (placementId: string) =>
      (
        await QuotationsService.confirmPlacement({
          path: { placement_id: placementId },
          body: {
            carrier_confirmation_document_id: schedules[placementId],
            carrier_policy_number: carrierPolicyNo.trim() || null,
            issue_risk_note: true,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["placements"] })
      queryClient.invalidateQueries({ queryKey: ["policies"] })
      showSuccessToast(
        "Placement confirmed — authoritative Policy & PolicyTerm issued.",
      )
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Confirmation blocked (verify KYC/readiness)",
      ),
  })

  const clientMap = new Map(
    (clientsData?.data ?? []).map((c) => [c.id, c.name]),
  )

  const opportunities = oppsData ?? []
  const revisions = revisionsData ?? []
  const placements = placementsData ?? []

  return (
    <div className="flex flex-col gap-6 pb-12">
      <PageHeader
        eyebrow="New Business & Placement"
        title="Quotations & Placements"
        subtitle="Compare immutable multi-carrier quote revisions, accept client instructions, and confirm insurer placements."
      />

      <Tabs defaultValue="opportunities" className="w-full">
        <TabsList variant="line" className="border-b">
          <TabsTrigger value="opportunities">
            Quotation Opportunities
          </TabsTrigger>
          <TabsTrigger value="placements">
            Placement Requests ({placements.length})
          </TabsTrigger>
        </TabsList>

        <TabsContent value="opportunities" className="pt-4 space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="text-sm">
                Open Quotation Opportunity
              </CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <Select
                value={oppClientId}
                onValueChange={(v) => setOppClientId(v ?? "")}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue placeholder="Select client or enquiry..." />
                </SelectTrigger>
                <SelectContent>
                  {(clientsData?.data ?? []).map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Input
                value={oppTitle}
                onChange={(e) => setOppTitle(e.target.value)}
                placeholder="Quote title (e.g. KDK 901M Motor Comp)"
                className="h-8 text-xs"
              />
              <Button
                type="button"
                size="sm"
                className="h-8 gap-1.5"
                disabled={
                  !oppClientId ||
                  !oppTitle.trim() ||
                  createOppMutation.isPending
                }
                onClick={() => createOppMutation.mutate()}
              >
                <Plus className="size-3.5" />
                Create Opportunity
              </Button>
            </CardContent>
          </Card>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <Card className="lg:col-span-1">
              <CardHeader>
                <CardTitle className="text-sm">
                  Opportunities ({opportunities.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {opportunities.map((opp) => (
                  <button
                    key={opp.id}
                    type="button"
                    onClick={() => setSelectedOppId(opp.id)}
                    className={`w-full text-left rounded-lg border p-2.5 transition-colors cursor-pointer ${
                      selectedOppId === opp.id
                        ? "border-primary bg-primary/5"
                        : "hover:bg-muted/40"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-bold">
                        {opp.opportunity_number}
                      </span>
                      <Badge variant="outline">{opp.status}</Badge>
                    </div>
                    <div className="font-medium mt-1">{opp.title}</div>
                    <div className="text-muted-foreground">
                      {clientMap.get(opp.client_id) || opp.client_id}
                    </div>
                  </button>
                ))}
              </CardContent>
            </Card>

            <Card className="lg:col-span-2">
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle className="text-sm">
                  {selectedOppId
                    ? "Immutable Revisions & Offer Comparison"
                    : "Select an Opportunity"}
                </CardTitle>
                {selectedOppId &&
                  opportunities.find((o) => o.id === selectedOppId)?.status ===
                    "accepted" && (
                    <Button
                      size="sm"
                      className="h-7 text-xs gap-1"
                      onClick={() => convertMutation.mutate(selectedOppId)}
                    >
                      Convert to Placement
                    </Button>
                  )}
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                {selectedOppId && (
                  <>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 rounded-lg border p-3 bg-muted/20">
                      <Select
                        value={revSourceType}
                        onValueChange={(v) =>
                          setRevSourceType(v as QuotationSourceType)
                        }
                      >
                        <SelectTrigger className="h-8 text-xs">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="external_carrier_offer">
                            External Carrier Offer
                          </SelectItem>
                          <SelectItem value="advisory_rating">
                            Advisory Rating
                          </SelectItem>
                        </SelectContent>
                      </Select>
                      <Select
                        value={revInsurerId}
                        onValueChange={(v) => setRevInsurerId(v ?? "")}
                      >
                        <SelectTrigger className="h-8 text-xs">
                          <SelectValue placeholder="Insurer..." />
                        </SelectTrigger>
                        <SelectContent>
                          {(insurersData?.data ?? []).map((ins) => (
                            <SelectItem key={ins.id} value={ins.id}>
                              {ins.name}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      <Select
                        value={revProductId}
                        onValueChange={(v) => setRevProductId(v ?? "")}
                      >
                        <SelectTrigger className="h-8 text-xs">
                          <SelectValue placeholder="Product..." />
                        </SelectTrigger>
                        <SelectContent>
                          {(productsData?.data ?? []).map((p) => (
                            <SelectItem key={p.id} value={p.id}>
                              {p.name}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      <Input
                        value={revSumInsured}
                        onChange={(e) => setRevSumInsured(e.target.value)}
                        placeholder="Sum Insured"
                        className="h-8 text-xs font-mono text-right"
                      />
                      <Input
                        value={revTotalPremium}
                        onChange={(e) => setRevTotalPremium(e.target.value)}
                        placeholder="Inclusive Total KES"
                        className="h-8 text-xs font-mono text-right"
                      />
                      <div className="flex items-center gap-2">
                        <Input
                          type="date"
                          value={revValidUntil}
                          onChange={(e) => setRevValidUntil(e.target.value)}
                          className="h-8 text-xs font-mono"
                        />
                        <Button
                          type="button"
                          size="sm"
                          className="h-8 shrink-0"
                          disabled={
                            !revInsurerId ||
                            !revProductId ||
                            addRevMutation.isPending
                          }
                          onClick={() => addRevMutation.mutate()}
                        >
                          Add Rev
                        </Button>
                      </div>
                    </div>

                    <div className="space-y-2">
                      {revisions.map((rev) => (
                        <div
                          key={rev.id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border p-3"
                        >
                          <div>
                            <div className="font-mono font-bold">
                              Rev #{rev.revision_number} · {rev.source_type}
                            </div>
                            <div className="text-muted-foreground">
                              Valid until: {rev.valid_until || "—"} · Total:{" "}
                              <span className="font-mono font-semibold text-foreground">
                                {formatCurrency(Number(rev.total_premium))}
                              </span>
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              className="h-7 text-xs gap-1"
                              onClick={() => setPreviewRevId(rev.id)}
                            >
                              <FileText className="size-3" />
                              Quote A4
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              className="h-7 text-xs gap-1"
                              onClick={() => acceptRevMutation.mutate(rev.id)}
                            >
                              <CheckCircle2 className="size-3" />
                              Accept
                            </Button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        <TabsContent value="placements" className="pt-4 space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="text-sm">
                Direct Placement (Client Already Agreed)
              </CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-1 sm:grid-cols-6 gap-2">
              <Select
                value={directClientId}
                onValueChange={(v) => setDirectClientId(v ?? "")}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue placeholder="Client..." />
                </SelectTrigger>
                <SelectContent>
                  {(clientsData?.data ?? []).map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select
                value={directProductId}
                onValueChange={(v) => setDirectProductId(v ?? "")}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue placeholder="Product..." />
                </SelectTrigger>
                <SelectContent>
                  {(productsData?.data ?? []).map((p) => (
                    <SelectItem key={p.id} value={p.id}>
                      {p.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Input
                type="date"
                value={directStart}
                onChange={(e) => setDirectStart(e.target.value)}
                className="h-8 text-xs font-mono"
              />
              <Input
                type="date"
                value={directEnd}
                onChange={(e) => setDirectEnd(e.target.value)}
                className="h-8 text-xs font-mono"
              />
              <Input
                aria-label="Client instructions"
                placeholder="Client instructions"
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
              />
              <Input
                value={directTotal}
                onChange={(e) => setDirectTotal(e.target.value)}
                className="h-8 text-xs font-mono text-right"
                placeholder="Total Premium"
              />
              <Button
                type="button"
                size="sm"
                className="h-8"
                disabled={
                  !instruction.trim() ||
                  !directClientId ||
                  !directProductId ||
                  createDirectMutation.isPending
                }
                onClick={() => createDirectMutation.mutate()}
              >
                Create Direct
              </Button>
            </CardContent>
          </Card>

          <div className="space-y-2 text-xs">
            <div className="flex items-center gap-2">
              <Label className="text-xs">
                Carrier Policy Number for Confirmation
              </Label>
              <Input
                value={carrierPolicyNo}
                onChange={(e) => setCarrierPolicyNo(e.target.value)}
                placeholder="Optional carrier policy number..."
                className="h-8 w-64 text-xs font-mono"
              />
            </div>

            {placements.map((pl) => (
              <Card key={pl.id}>
                <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold">
                        {pl.internal_reference}
                      </span>
                      <Badge variant="outline">{pl.status}</Badge>
                      <span>{clientMap.get(pl.client_id) || pl.client_id}</span>
                    </div>
                    <div className="text-muted-foreground font-mono">
                      {pl.coverage_start} to {pl.coverage_end} ·{" "}
                      {formatCurrency(Number(pl.total_premium))}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {pl.status === "client_instructed" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs gap-1"
                        onClick={() => submitPlacementMutation.mutate(pl.id)}
                      >
                        <Send className="size-3" />
                        Submit to Insurer
                      </Button>
                    )}
                    {pl.status === "submitted_to_carrier" && (
                      <Label>
                        Carrier schedule
                        <Input
                          type="file"
                          accept="application/pdf"
                          disabled={upload.isPending}
                          onChange={(event) => {
                            const file = event.target.files?.[0]
                            setSchedules((prev) => ({ ...prev, [pl.id]: "" }))
                            if (file)
                              upload.mutate(
                                {
                                  file,
                                  entity_id: pl.client_id,
                                  entity_type: "Client",
                                  document_type: "policy_schedule",
                                  metadata: { placement_id: pl.id },
                                },
                                {
                                  onSuccess: (doc) =>
                                    setSchedules((prev) => ({
                                      ...prev,
                                      [pl.id]: doc.id,
                                    })),
                                },
                              )
                          }}
                        />
                      </Label>
                    )}
                    {pl.status === "submitted_to_carrier" && (
                      <Button
                        type="button"
                        size="sm"
                        className="h-7 text-xs gap-1"
                        disabled={
                          !schedules[pl.id] ||
                          confirmPlacementMutation.isPending
                        }
                        onClick={() => confirmPlacementMutation.mutate(pl.id)}
                      >
                        <CheckCircle2 className="size-3" />
                        Confirm &amp; Issue Cover
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </TabsContent>
      </Tabs>

      {previewRevId && (
        <Dialog
          open={Boolean(previewRevId)}
          onOpenChange={(o) => !o && setPreviewRevId(null)}
        >
          <DialogContent className="sm:max-w-4xl max-h-[90vh] overflow-y-auto">
            <DialogHeader>
              <DialogTitle>Quotation Proposal A4 Preview</DialogTitle>
            </DialogHeader>
            <CanonicalDocumentViewer
              resourceType="quotation"
              resourceId={previewRevId}
              title="Quotation Proposal"
              onDownloadPdf={() =>
                exportPdf({
                  resource_type: "quotation",
                  resource_id: previewRevId,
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
