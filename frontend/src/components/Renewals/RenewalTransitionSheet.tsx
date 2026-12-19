import { Link } from "@tanstack/react-router"
import {
  AlertCircle,
  ArrowRight,
  Calculator,
  CheckCircle2,
  Copy,
  CreditCard,
  ExternalLink,
  FileText,
  Printer,
  Receipt,
  RefreshCw,
  Send,
  Shield,
  ShieldAlert,
  User,
} from "lucide-react"
import { useEffect, useState } from "react"
import {
  type CalculationQuoteResponse,
  CalculationsService,
  type RenewalStatus,
} from "@/client"
import { CanonicalDocumentViewer } from "@/components/Documents/CanonicalDocumentViewer"
import { AdvisoryRatingCalculator } from "@/components/Insurance/AdvisoryRatingCalculator"
import {
  buildRenewalFinancialUpdatePayload,
  buildRenewalInitiationPayload,
  buildRenewalTransitionPayload,
  calculateRenewalPremiumDelta,
  computeRenewalPeriodEnd,
  computeRenewalPeriodStart,
  formatAdvisoryRatingNote,
  isOptimisticConcurrencyConflict,
} from "@/components/Renewals/renewalWorkflow"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { CurrencyInput } from "@/components/ui/currency-input"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import { Textarea } from "@/components/ui/textarea"
import { usePolicyClaimsAdvocacySummary } from "@/hooks/useClaims"
import useCustomToast from "@/hooks/useCustomToast"
import { useDocumentPdfExport } from "@/hooks/useDocumentJobs"
import { usePolicy } from "@/hooks/usePolicies"
import {
  useBindRenewalCalculation,
  useCreateRenewal,
  useRenewal,
  useRenewalComparison,
  useRenewals,
  useTransitionRenewal,
  useUpdateRenewal,
} from "@/hooks/useRenewals"
import { cn } from "@/lib/utils"
import { formatCurrency } from "@/utils"
import { extractCoverSummary } from "@/utils/coverSnapshot"
import { type EvidenceInput, RenewalEvidence } from "./RenewalEvidence"
import { RENEWAL_WORKFLOW_STAGES } from "./renewalWorkflow"

interface RenewalInvitationPreviewDialogProps {
  renewalId: string
  open: boolean
  onOpenChange: (open: boolean) => void
}

function RenewalInvitationPreviewDialog({
  renewalId,
  open,
  onOpenChange,
}: RenewalInvitationPreviewDialogProps) {
  const { exportPdf, isExporting } = useDocumentPdfExport()
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-4xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Renewal Invitation Letter Preview</DialogTitle>
        </DialogHeader>
        <CanonicalDocumentViewer
          resourceType="invitation"
          resourceId={renewalId}
          title="Renewal Invitation Letter"
          onDownloadPdf={() =>
            exportPdf({
              resource_type: "invitation",
              resource_id: renewalId,
            })
          }
          isDownloadingPdf={isExporting}
        />
      </DialogContent>
    </Dialog>
  )
}

interface RenewalTransitionSheetProps {
  isOpen: boolean
  onOpenChange: (open: boolean) => void
  policyId: string | null | undefined
  renewalId?: string | null
  clientName?: string
  coverageEnd?: string | null
}

export function RenewalTransitionSheet({
  isOpen,
  onOpenChange,
  policyId,
  renewalId,
  clientName,
  coverageEnd,
}: RenewalTransitionSheetProps) {
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { data: policy } = usePolicy(policyId ?? "")
  const { data: directRenewal } = useRenewal(renewalId ?? "")
  const { data: policyRenewals } = useRenewals(
    !renewalId && policyId ? policyId : undefined,
  )
  const renewal = renewalId
    ? directRenewal
    : policyId
      ? policyRenewals?.data?.find(
          (r) =>
            r.policy_id === policyId &&
            r.status !== "completed" &&
            r.status !== "cancelled",
        )
      : undefined
  const [invitationPreviewOpen, setInvitationPreviewOpen] = useState(false)
  const { data: comparison } = useRenewalComparison(renewal?.id, isOpen)
  const [evidence, setEvidence] = useState<EvidenceInput>({})
  const [termStart, setTermStart] = useState("")
  const [termEnd, setTermEnd] = useState("")
  const expiry =
    policy?.coverage_end ?? policy?.active_note?.coverage_end ?? coverageEnd
  useEffect(() => {
    if (!isOpen) return
    const start = expiry ? computeRenewalPeriodStart(expiry) : ""
    setTermStart(start)
    setTermEnd(start ? computeRenewalPeriodEnd(start) : "")
  }, [expiry, isOpen])
  const createRenewalMutation = useCreateRenewal()
  const transitionMutation = useTransitionRenewal()
  const updateMutation = useUpdateRenewal()
  const bindCalculationMutation = useBindRenewalCalculation()
  const { data: claimsSummary } = usePolicyClaimsAdvocacySummary(policy?.id)

  const [proposedPremium, setProposedPremium] = useState<number>(0)
  const [agreedPremium, setAgreedPremium] = useState<number>(0)
  const [carrierDocKey, setCarrierDocKey] = useState<string>("")
  const [notes, setNotes] = useState<string>("")
  const [ratingCalcOpen, setRatingCalcOpen] = useState<boolean>(false)

  const handleApplyRating = async (result: CalculationQuoteResponse) => {
    setEvidence({})
    const grossTotal = Number(result.total_premium || 0)
    const netPremium = Number(result.net_premium || 0)
    const totalLevies = Number(result.total_taxes || 0)
    setProposedPremium(grossTotal)
    if (
      !agreedPremium ||
      agreedPremium === Number(renewal?.proposed_premium || 0)
    ) {
      setAgreedPremium(grossTotal)
    }
    const breakdownNote = `Advisory rating calculated: Gross KES ${grossTotal.toLocaleString()} (Net KES ${netPremium.toLocaleString()}, Levies KES ${totalLevies.toLocaleString()})`
    setNotes((prev) => (prev ? `${prev}\n${breakdownNote}` : breakdownNote))

    const rateTableId =
      typeof result.rule_provenance?.rate_table_id === "string"
        ? result.rule_provenance.rate_table_id
        : undefined
    if (policy && renewal && rateTableId) {
      try {
        const created = await CalculationsService.createCalculation({
          body: {
            policy_id: policy.id,
            renewal_id: renewal.id,
            business_event: "renewal",
            rate_table_id: rateTableId,
            inputs: (result.calculation_detail ?? {}) as Record<
              string,
              unknown
            >,
            is_selected: false,
          },
        })
        if (created.data?.id) {
          await bindCalculationMutation.mutateAsync({
            id: renewal.id,
            data: {
              calculation_id: created.data.id,
              expected_version: renewal.version,
            },
          })
          showSuccessToast("Calculated quote persisted and bound to renewal.")
        }
      } catch (err: unknown) {
        showErrorToast(
          err instanceof Error
            ? err.message
            : "Failed to bind calculated quote to renewal.",
        )
      }
    }
  }

  // Sync state when renewal opens
  useEffect(() => {
    setEvidence({})
    if (renewal && isOpen) {
      setProposedPremium(Number(renewal.proposed_premium || 0))
      setAgreedPremium(Number(renewal.agreed_premium || 0))
      setCarrierDocKey(renewal.carrier_document_key || "")
      setNotes(renewal.notes || "")
    } else {
      setProposedPremium(0)
      setAgreedPremium(0)
      setCarrierDocKey("")
      setNotes("")
    }
  }, [renewal, isOpen])

  if (!policy || (renewal && renewal.policy_id !== policy.id)) return null

  const currentStatus = renewal?.status || "awaiting_carrier"
  const currentStageIndex = RENEWAL_WORKFLOW_STAGES.findIndex(
    (s) => s.status === currentStatus,
  )
  const editable =
    !!renewal &&
    ["awaiting_carrier", "carrier_received", "changes_requested"].includes(
      currentStatus,
    )
  const activeNote = policy.active_note
  const prevPremium = Number(
    renewal?.previous_premium || activeNote?.total_amount || 0,
  )

  // Handle Initiating Renewal if not yet started
  const handleInitiate = async () => {
    if (!termStart || !termEnd || termEnd < termStart) return
    try {
      await createRenewalMutation.mutateAsync(
        buildRenewalInitiationPayload({
          policyId: policy.id,
          startDate: termStart,
          endDate: termEnd,
          previousPremium: prevPremium,
          proposedPremium,
          notes,
        }),
      )
      showSuccessToast("Renewal workflow initiated successfully.")
    } catch (err: unknown) {
      showErrorToast(
        err instanceof Error ? err.message : "Failed to initiate renewal.",
      )
    }
  }

  // Handle Stage Transition with OCC
  const handleTransition = async (targetStatus: RenewalStatus) => {
    if (!renewal) return
    const needsEvidence = ["client_invited", "paid", "completed"].includes(
      targetStatus,
    )
    if (needsEvidence && (!evidence.document_id || !evidence.confirmed)) {
      showErrorToast("Select and review the supporting document first.")
      return
    }
    try {
      await transitionMutation.mutateAsync({
        id: renewal.id,
        data: {
          ...(needsEvidence ? evidence : {}),
          proposed_premium:
            targetStatus === "client_invited" && proposedPremium > 0
              ? String(proposedPremium)
              : undefined,
          ...buildRenewalTransitionPayload({
            targetStatus,
            expectedVersion: renewal.version,
            agreedPremium:
              targetStatus === "client_invited" ? agreedPremium : 0,
            notes: notes !== renewal.notes ? notes : "",
          }),
        },
      })
      showSuccessToast(
        `Renewal transitioned to ${targetStatus.replace(/_/g, " ")}.`,
      )
    } catch (err: unknown) {
      if (isOptimisticConcurrencyConflict(err)) {
        showErrorToast(
          "Version conflict (OCC): This renewal was updated by another user. The latest state has been refreshed.",
        )
      } else {
        showErrorToast(
          typeof (err as { response?: { data?: { detail?: unknown } } })
            ?.response?.data?.detail === "string"
            ? (err as { response: { data: { detail: string } } }).response.data
                .detail
            : "Could not update this renewal. Check the details and try again.",
        )
      }
    }
  }

  // Handle Saving Financials
  const handleSaveFinancials = async () => {
    if (!renewal) return
    try {
      await updateMutation.mutateAsync({
        id: renewal.id,
        data: buildRenewalFinancialUpdatePayload({
          expectedVersion: renewal.version,
          proposedPremium,
          agreedPremium,
          carrierDocumentKey: carrierDocKey,
          notes,
        }),
      })
      showSuccessToast("Renewal financials & terms updated.")
    } catch (err: unknown) {
      if (isOptimisticConcurrencyConflict(err)) {
        showErrorToast("Version conflict: Refreshed latest renewal state.")
      } else {
        showErrorToast(
          err instanceof Error ? err.message : "Failed to update financials.",
        )
      }
    }
  }

  const isPending =
    createRenewalMutation.isPending ||
    transitionMutation.isPending ||
    updateMutation.isPending

  const delta = calculateRenewalPremiumDelta(
    prevPremium,
    proposedPremium,
    agreedPremium,
  )

  return (
    <Sheet open={isOpen} onOpenChange={onOpenChange}>
      <SheetContent className="w-full data-[side=right]:w-full sm:max-w-xl data-[side=right]:sm:max-w-xl overflow-y-auto flex flex-col gap-6 p-6">
        <SheetHeader className="space-y-1.5 border-b pb-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-mono font-semibold text-muted-foreground uppercase tracking-wider">
              Renewal Review
            </span>
            {!renewal && (
              <Badge
                variant="outline"
                className="text-xs text-amber-600 border-amber-500/30"
              >
                Uninitiated
              </Badge>
            )}
          </div>
          <SheetTitle className="text-xl font-bold flex items-center gap-2">
            <Shield className="size-5 text-primary" />
            <span className="font-mono">{policy.policy_number}</span>
          </SheetTitle>
          <SheetDescription className="text-sm text-muted-foreground flex items-center gap-1.5">
            <User className="size-3.5" />
            <span>{clientName || "Client Portfolio"}</span>
            <span>•</span>
            <span>
              Expires: {activeNote?.coverage_end || coverageEnd || "N/A"}
            </span>
          </SheetDescription>
        </SheetHeader>

        {/* 6-Stage Visual Stepper */}
        <div className="flex flex-col gap-2">
          <Label className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Workflow Progress
          </Label>
          <div className="grid grid-cols-3 gap-2">
            {RENEWAL_WORKFLOW_STAGES.map((s, idx) => {
              const isCurrent = s.status === currentStatus && !!renewal
              const isPast =
                renewal &&
                currentStageIndex > idx &&
                currentStatus !== "cancelled"
              const Icon = s.icon

              return (
                <div
                  key={s.status}
                  className={cn(
                    "flex flex-col gap-1 p-2.5 rounded-lg border text-xs transition-all",
                    isCurrent &&
                      "ring-2 ring-primary border-transparent font-medium",
                    isCurrent && s.color,
                    isPast && "bg-muted/40 border-border text-muted-foreground",
                    !isCurrent &&
                      !isPast &&
                      "bg-background border-dashed text-muted-foreground/60",
                  )}
                >
                  <div className="flex items-center justify-between">
                    <Icon className="size-3.5" />
                    {isPast && (
                      <CheckCircle2 className="size-3 text-emerald-500" />
                    )}
                    {isCurrent && (
                      <span className="size-1.5 rounded-full bg-current animate-pulse" />
                    )}
                  </div>
                  <span className="font-medium text-[11px] leading-tight mt-1 truncate">
                    {s.shortLabel}
                  </span>
                </div>
              )
            })}
          </div>
        </div>

        {/* Claims Advocacy & Underwriting Loss Ratio Intelligence */}
        {claimsSummary && (
          <div className="flex flex-col gap-2.5 rounded-lg border bg-muted/20 p-3.5 text-xs">
            <div className="flex items-center justify-between border-b pb-2">
              <div className="flex items-center gap-2">
                <ShieldAlert className="size-4 text-primary" />
                <span className="font-bold uppercase tracking-wider text-foreground text-[11px]">
                  Claims Experience & Loss Ratio
                </span>
              </div>
              <div>
                {claimsSummary.advocacy_rating === "EXCELLENT" ? (
                  <Badge
                    variant="outline"
                    className="text-[10px] font-semibold bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20"
                  >
                    EXCELLENT ({claimsSummary.loss_ratio_percent}%)
                  </Badge>
                ) : claimsSummary.advocacy_rating === "GOOD" ? (
                  <Badge
                    variant="outline"
                    className="text-[10px] font-semibold bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/20"
                  >
                    GOOD ({claimsSummary.loss_ratio_percent}%)
                  </Badge>
                ) : (
                  <Badge
                    variant="outline"
                    className="text-[10px] font-semibold bg-rose-500/10 text-rose-700 dark:text-rose-400 border-rose-500/20"
                  >
                    HIGH_RISK ({claimsSummary.loss_ratio_percent}%)
                  </Badge>
                )}
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2 text-center pt-1">
              <div className="p-2 rounded bg-background border">
                <span className="text-[10px] text-muted-foreground uppercase block">
                  Incurred Claims
                </span>
                <span className="font-mono tabular-nums text-xs font-bold text-foreground">
                  {formatCurrency(claimsSummary.total_incurred_claims)}
                </span>
              </div>

              <div className="p-2 rounded bg-background border">
                <span className="text-[10px] text-muted-foreground uppercase block">
                  Settled Claims
                </span>
                <span className="font-mono tabular-nums text-xs font-bold text-emerald-600 dark:text-emerald-400">
                  {formatCurrency(claimsSummary.total_settled)}
                </span>
              </div>

              <div className="p-2 rounded bg-background border">
                <span className="text-[10px] text-muted-foreground uppercase block">
                  Open Reserves
                </span>
                <span className="font-mono tabular-nums text-xs font-bold text-amber-600 dark:text-amber-400">
                  {formatCurrency(claimsSummary.total_open_reserves)}
                </span>
              </div>
            </div>

            <p className="text-[11px] text-muted-foreground italic">
              {formatAdvisoryRatingNote(claimsSummary.advocacy_note)}
            </p>
          </div>
        )}

        {!renewal && (
          <div className="grid grid-cols-2 gap-2 text-sm">
            <label htmlFor="renewal-starts">
              Cover starts
              <Input
                id="renewal-starts"
                type="date"
                value={termStart}
                onChange={(e) => {
                  setTermStart(e.target.value)
                  setTermEnd(
                    e.target.value
                      ? computeRenewalPeriodEnd(e.target.value)
                      : "",
                  )
                }}
              />
            </label>
            <label htmlFor="renewal-ends">
              Cover ends
              <Input
                id="renewal-ends"
                type="date"
                min={termStart}
                value={termEnd}
                onChange={(e) => setTermEnd(e.target.value)}
              />
            </label>
          </div>
        )}
        {renewal && (
          <RenewalEvidence
            key={`${renewal.id}-${renewal.version}`}
            renewal={renewal}
            value={evidence}
            onChange={setEvidence}
          />
        )}
        {/* Financial Schedule */}
        <div className="flex flex-col gap-3 rounded-lg border bg-muted/20 p-4">
          <div className="flex items-center justify-between border-b pb-2">
            <span className="text-xs font-bold uppercase tracking-wider text-foreground">
              Renewal Terms & Premium
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={!editable}
                onClick={() => setRatingCalcOpen(true)}
                className="h-6 text-[11px] gap-1 px-2 border-primary/30 text-primary hover:bg-primary/5"
              >
                <Calculator className="size-3" />
                Calculate Premium
              </Button>
              {delta !== 0 && (
                <span
                  className={cn(
                    "text-xs font-mono font-bold px-2 py-0.5 rounded-full",
                    delta > 0
                      ? "bg-rose-500/10 text-rose-600 dark:text-rose-400"
                      : "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
                  )}
                >
                  {delta > 0
                    ? `+${formatCurrency(delta)}`
                    : formatCurrency(delta)}
                </span>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label className="text-[11px] text-muted-foreground uppercase">
                Expiring Term Premium
              </Label>
              <div className="mt-1 font-mono tabular-nums text-sm font-semibold text-foreground">
                {formatCurrency(prevPremium)}
              </div>
            </div>

            <div>
              <Label className="text-[11px] text-muted-foreground uppercase">
                Insurer Proposed Premium
              </Label>
              <div className="mt-1">
                <CurrencyInput
                  value={proposedPremium}
                  onValueChange={(amount) => {
                    setEvidence((prev) => ({ ...prev, confirmed: false }))
                    setProposedPremium(amount)
                  }}
                  disabled={!editable}
                  className="font-mono text-sm h-8"
                />
              </div>
            </div>

            <div>
              <Label className="text-[11px] text-muted-foreground uppercase">
                Agreed / Bound Premium
              </Label>
              <div className="mt-1">
                <CurrencyInput
                  value={agreedPremium}
                  onValueChange={(amount) => {
                    setEvidence((prev) => ({ ...prev, confirmed: false }))
                    setAgreedPremium(amount)
                  }}
                  disabled={!editable}
                  className="font-mono text-sm h-8"
                />
              </div>
            </div>

            <div>
              <Label className="text-[11px] text-muted-foreground uppercase">
                Insurer Reference
              </Label>
              <div className="mt-1">
                <Input
                  value={carrierDocKey}
                  onChange={(e) => setCarrierDocKey(e.target.value)}
                  placeholder="e.g. QTE-2026-JAG"
                  disabled={!editable}
                  className="font-mono text-xs h-8"
                />
              </div>
            </div>
          </div>

          {editable && (
            <div className="flex justify-end pt-2">
              <Button
                size="sm"
                variant="ghost"
                onClick={handleSaveFinancials}
                disabled={isPending}
                className="text-xs h-7"
              >
                Save Schedule Changes
              </Button>
            </div>
          )}
        </div>

        {/* Operational Notes */}
        <div className="flex flex-col gap-1.5">
          <Label className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Agent & Negotiation Notes
          </Label>
          <Textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Log insurer discussions, loss ratio adjustments, or client concessions..."
            rows={3}
            disabled={
              currentStatus === "completed" || currentStatus === "cancelled"
            }
            className="text-xs"
          />
        </div>

        {/* Expiring vs Proposed Comparison & Branded Invitation Preview */}
        {renewal && (
          <div className="rounded-lg border bg-card p-3 space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2">
              <span className="font-bold uppercase tracking-wider text-muted-foreground">
                Term Comparison (Expiring vs Renewal)
              </span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-7 text-xs gap-1.5 cursor-pointer"
                onClick={() => setInvitationPreviewOpen(true)}
              >
                <FileText className="size-3.5" />
                Preview Invitation A4
              </Button>
            </div>
            {comparison && (
              <div className="grid grid-cols-2 gap-2 pt-1 border-t">
                <div>
                  <span className="text-muted-foreground">
                    Expiring Sum Insured:
                  </span>{" "}
                  <span className="font-mono font-medium">
                    {String(
                      (comparison as Record<string, any>)
                        .expiring_sum_insured ?? "unknown",
                    )}
                  </span>
                </div>
                <div>
                  <span className="text-muted-foreground">
                    Proposed Sum Insured:
                  </span>{" "}
                  <span className="font-mono font-medium">
                    {String(
                      (comparison as Record<string, any>)
                        .proposed_sum_insured ?? "unknown",
                    )}
                  </span>
                </div>
                <div>
                  <span className="text-muted-foreground">
                    Expiring Excess:
                  </span>{" "}
                  <span className="font-mono font-medium">
                    {String(
                      (comparison as Record<string, any>).expiring_excess ??
                        "unknown",
                    )}
                  </span>
                </div>
                <div>
                  <span className="text-muted-foreground">
                    Proposed Excess:
                  </span>{" "}
                  <span className="font-mono font-medium">
                    {String(
                      (comparison as Record<string, any>).proposed_excess ??
                        "unknown",
                    )}
                  </span>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Workflow Actions */}
        <div className="flex flex-col gap-2 pt-2 border-t">
          <span className="text-xs font-bold uppercase tracking-wider text-muted-foreground mb-1">
            Available State Actions
          </span>

          {!renewal ? (
            <Button
              onClick={handleInitiate}
              disabled={
                isPending ||
                !!renewalId ||
                !termStart ||
                !termEnd ||
                termEnd < termStart
              }
              className="w-full gap-2 font-medium"
            >
              <RefreshCw
                className={cn("size-4", isPending && "animate-spin")}
              />
              Start renewal
            </Button>
          ) : (
            <div className="flex flex-col gap-2">
              {currentStatus === "awaiting_carrier" && (
                <Button
                  onClick={() => handleTransition("carrier_received")}
                  disabled={isPending}
                  className="w-full gap-2"
                >
                  <FileText className="size-4" />
                  Mark Insurer Terms Received
                  <ArrowRight className="size-4 ml-auto" />
                </Button>
              )}

              {currentStatus === "carrier_received" && (
                <Button
                  onClick={() => handleTransition("client_invited")}
                  disabled={isPending}
                  className="w-full gap-2"
                >
                  <Send className="size-4" />
                  Record reviewed invitation
                  <ArrowRight className="size-4 ml-auto" />
                </Button>
              )}

              {currentStatus === "client_invited" && (
                <div className="grid grid-cols-2 gap-2">
                  <Button
                    variant="outline"
                    onClick={() => handleTransition("changes_requested")}
                    disabled={isPending}
                    className="gap-1.5 text-purple-600 border-purple-500/30 hover:bg-purple-500/10"
                  >
                    <AlertCircle className="size-3.5" />
                    Client Requests Changes
                  </Button>
                  <Button
                    onClick={() => handleTransition("paid")}
                    disabled={isPending}
                    className="gap-1.5"
                  >
                    <CreditCard className="size-3.5" />
                    Record verified insurer receipt
                  </Button>
                </div>
              )}

              {currentStatus === "changes_requested" && (
                <Button
                  onClick={() => handleTransition("client_invited")}
                  disabled={isPending}
                  className="w-full gap-2"
                >
                  <Send className="size-4" />
                  Record revised invitation
                  <ArrowRight className="size-4 ml-auto" />
                </Button>
              )}

              {currentStatus === "paid" && (
                <Button
                  variant="outline"
                  disabled={isPending}
                  onClick={() => handleTransition("changes_requested")}
                >
                  Reopen terms for review
                </Button>
              )}
              {currentStatus === "paid" && (
                <Button
                  onClick={() => handleTransition("completed")}
                  disabled={isPending}
                  className="w-full gap-2 font-semibold"
                >
                  <CheckCircle2 className="size-4" />
                  Complete confirmed renewal
                  <ArrowRight className="size-4 ml-auto" />
                </Button>
              )}

              {currentStatus === "completed" && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between p-3 rounded-lg bg-emerald-500/10 text-emerald-800 dark:text-emerald-300 border border-emerald-500/20 text-xs font-semibold">
                    <div className="flex items-center gap-2">
                      <CheckCircle2 className="size-4 text-emerald-600 shrink-0" />
                      <span>Renewal completed</span>
                    </div>
                    <span className="font-mono text-[10px] uppercase">
                      Confirmed term
                    </span>
                  </div>

                  {/* Outbound Document Packet */}
                  <div className="rounded-xl border bg-muted/20 p-3.5 space-y-3">
                    <div className="flex items-center justify-between border-b pb-2">
                      <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-foreground">
                        <FileText className="size-3.5 text-primary" />
                        Outbound Document Packet
                      </div>
                      <Badge
                        variant="outline"
                        className="text-[10px] font-mono"
                      >
                        Review documents
                      </Badge>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {policy.active_note?.coverage_start ===
                        renewal.renewal_period_start &&
                        policy.active_note?.coverage_end ===
                          renewal.renewal_period_end &&
                        policy.active_note?.id && (
                          <Button
                            variant="outline"
                            size="sm"
                            className="h-9 justify-start text-xs gap-2 bg-background hover:bg-muted/80 cursor-pointer"
                            onClick={() => {
                              if (policy.active_note?.id) {
                                window.open(
                                  `/print/risk-notes/${policy.active_note.id}`,
                                  "_blank",
                                )
                              }
                            }}
                          >
                            <Printer className="size-3.5 text-primary" />
                            <span className="truncate">
                              Underwriter Risk Note
                            </span>
                          </Button>
                        )}

                      <Button
                        variant="outline"
                        size="sm"
                        className="h-9 justify-start text-xs gap-2 bg-background hover:bg-muted/80 cursor-pointer"
                        render={
                          <Link
                            to="/clients/$clientId/invoices"
                            params={{ clientId: policy.client_id }}
                          >
                            <Receipt className="size-3.5 text-primary" />
                            <span className="truncate">
                              View client invoices
                            </span>
                          </Link>
                        }
                      />
                    </div>

                    {/* Copy Client Renewal Notice */}
                    <Button
                      variant="ghost"
                      size="sm"
                      className="w-full text-xs h-8 gap-1.5 border border-dashed hover:bg-muted cursor-pointer"
                      onClick={() => {
                        const msg = `Dear ${clientName || "Valued Client"},\nYour policy ${policy.policy_number} (${policy.product?.name || "Insurance"}) has been renewed for the period ${renewal.renewal_period_start} to ${renewal.renewal_period_end}.\nTotal Premium: KES ${Number(agreedPremium || proposedPremium).toLocaleString()}.\n\nThank you.`
                        navigator.clipboard.writeText(msg)
                        showSuccessToast(
                          "Client renewal confirmation copied to clipboard.",
                        )
                      }}
                    >
                      <Copy className="size-3 text-muted-foreground" />
                      Copy Client WhatsApp / SMS Notice
                    </Button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <SheetFooter className="mt-auto border-t pt-4 flex flex-row items-center justify-between sm:justify-between">
          <Button
            variant="ghost"
            size="sm"
            className="gap-1.5 text-xs text-muted-foreground"
            render={
              <Link
                to="/clients/$clientId/policies/$policyId"
                params={{
                  clientId: policy.client_id,
                  policyId: policy.id,
                }}
              >
                View Policy
                <ExternalLink className="size-3" />
              </Link>
            }
          />
          <div className="flex items-center gap-2">
            {renewal &&
              currentStatus !== "completed" &&
              currentStatus !== "cancelled" && (
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-destructive hover:text-destructive hover:bg-destructive/10"
                  disabled={transitionMutation.isPending}
                  onClick={() => handleTransition("cancelled")}
                >
                  Cancel Renewal
                </Button>
              )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => onOpenChange(false)}
            >
              Close
            </Button>
          </div>
        </SheetFooter>
      </SheetContent>

      <AdvisoryRatingCalculator
        isOpen={ratingCalcOpen}
        onOpenChange={setRatingCalcOpen}
        productId={policy?.product?.id}
        initialClass={policy?.product?.class_of_insurance || "Motor Private"}
        initialSumInsured={
          extractCoverSummary(activeNote?.cover_snapshot).sumInsured || 0
        }
        onApplyCalculation={handleApplyRating}
      />

      {renewal && invitationPreviewOpen && (
        <RenewalInvitationPreviewDialog
          renewalId={renewal.id}
          open={invitationPreviewOpen}
          onOpenChange={setInvitationPreviewOpen}
        />
      )}
    </Sheet>
  )
}
