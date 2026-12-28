import { createFileRoute } from "@tanstack/react-router"
import { FileDown, FileText, Mail } from "lucide-react"
import { Suspense, useCallback, useState } from "react"
import { ActivityTimeline } from "@/components/Activities/ActivityTimeline"
import { DataTable } from "@/components/Common/DataTable"
import { DocumentManager } from "@/components/Common/DocumentManager"
import ErrorComponent from "@/components/Common/ErrorComponent"
import { DocumentPreviewDrawer } from "@/components/Documents/DocumentPreviewDrawer"
import { EndorsementForm } from "@/components/Insurance/EndorsementForm"
import PendingItems from "@/components/Pending/PendingItems"
import { PolicyDashboardSkeleton } from "@/components/Policies/Dashboard/PolicyDashboardSkeleton"
import { PolicyHeader } from "@/components/Policies/Dashboard/PolicyHeader"
import { MedicalPolicyView } from "@/components/Policies/MedicalPolicyView"
import { PolicyTermsTab } from "@/components/Policies/PolicyTermsTab"
import { VehicleAssetCard } from "@/components/Policies/VehicleAssetCard"
import { RenewalTransitionSheet } from "@/components/Renewals/RenewalTransitionSheet"
import { getColumns as getRiskNoteColumns } from "@/components/RiskNotes/columns"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { clientDataQueries } from "@/data/client"
import { useAgencyBranding } from "@/hooks/useAgencyProfile"
import { useClient } from "@/hooks/useClients"
import { usePolicyDashboard } from "@/hooks/usePolicies"
import { useRenewals } from "@/hooks/useRenewals"
import { queryClient } from "@/queryClient"
import type { EnhancedPolicy, EnhancedRiskNote } from "@/types/insurance"
import { formatCurrency } from "@/utils"
import { derivePolicyDetailViewModel } from "@/utils/policyDetailViewModel"

// --- Route Definition ---

export const Route = createFileRoute(
  "/_layout/clients/$clientId/policies/$policyId",
)({
  component: PolicyDashboard,
  errorComponent: ErrorComponent,
  loader: ({ params }) =>
    queryClient.ensureQueryData(
      clientDataQueries.policies.detail(params.policyId),
    ),
})

// --- Main Page Component ---

function PolicyDashboard() {
  const { clientId, policyId } = Route.useParams()

  return (
    <Suspense fallback={<PolicyDashboardSkeleton />}>
      <PolicyDashboardContent clientId={clientId} policyId={policyId} />
    </Suspense>
  )
}

// --- Component Content (Suspended) ---

function PolicyDashboardContent({
  clientId,
  policyId,
}: {
  clientId: string
  policyId: string
}) {
  const { policy, latestRiskNote, riskNotes, isLoading } =
    usePolicyDashboard(policyId)

  // We need client name for breadcrumbs
  const { data: branding } = useAgencyBranding()
  const agencyName = branding?.agency_name || "Insurance Agency"
  const { data: client } = useClient(clientId)
  const { data: renewalsData } = useRenewals(policyId)
  const activeRenewal = renewalsData?.data?.find(
    (r) => r.status !== "completed" && r.status !== "cancelled",
  )

  const [previewDrawerOpen, setPreviewDrawerOpen] = useState(false)
  const [renewalSheetOpen, setRenewalSheetOpen] = useState(false)
  const [selectedRiskNote, setSelectedRiskNote] =
    useState<EnhancedRiskNote | null>(null)

  // State for Risk Note Form
  const [riskNoteFormOpen, setRiskNoteFormOpen] = useState(false)
  const [transactionType, setTransactionType] = useState("Endorsement")
  const [, setEditingRiskNoteId] = useState<string | undefined>()

  // Handlers
  const handleViewRiskNote = useCallback(
    (riskNoteId?: string, _mode?: string) => {
      const matched = riskNoteId
        ? riskNotes.find((rn) => rn.id === riskNoteId)
        : undefined
      setSelectedRiskNote((matched as EnhancedRiskNote) ?? null)
      setPreviewDrawerOpen(true)
    },
    [riskNotes],
  )

  const handleRenew = () => {
    setRenewalSheetOpen(true)
  }

  const handleEndorse = () => {
    setTransactionType("Endorsement")
    setEditingRiskNoteId(undefined)
    setRiskNoteFormOpen(true)
  }

  const [activeTab, setActiveTab] = useState(() => {
    if (typeof window !== "undefined") {
      const hash = window.location.hash.replace("#", "")
      if (hash === "risk-notes" || hash === "history") return "history"
      if (hash === "documents" || hash === "certificates") return "documents"
      if (hash === "timeline") return "timeline"
    }
    return "overview"
  })

  if (isLoading || !policy || !client) {
    return <PendingItems />
  }

  const {
    expiryDateStr,
    daysToExpiry,
    isMedical,
    isMotor,
    vehicle,
    displayName,
    rawSum,
    invoice,
    balanceDue,
    isSettled,
  } = derivePolicyDetailViewModel(policy as any, latestRiskNote as any)

  return (
    <div className="flex flex-col gap-6">
      <PolicyHeader
        clientName={client.name}
        clientId={client.id}
        policyNumber={policy.policy_number}
        displayName={displayName}
        status={policy.status || "Unknown"}
        onRenew={handleRenew}
        onEndorse={handleEndorse}
      />

      {activeRenewal && (
        <div
          data-testid="active-renewal-banner"
          className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm"
        >
          <div className="flex flex-col gap-0.5">
            <span className="font-semibold text-foreground">
              Renewal in progress (
              {(activeRenewal.status ?? "").replace(/_/g, " ")})
            </span>
            <span className="text-xs text-muted-foreground">
              Target renewal start: {activeRenewal.renewal_period_start ?? "—"}
            </span>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setRenewalSheetOpen(true)}
          >
            Open Renewal Workspace
          </Button>
        </div>
      )}

      <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
        <TabsList
          variant="line"
          className="w-full max-w-full overflow-x-auto justify-start border-b"
        >
          <TabsTrigger value="overview" className="flex-none px-3">
            Coverage
          </TabsTrigger>
          <TabsTrigger value="terms" className="flex-none px-3">
            Terms &amp; Cover
          </TabsTrigger>
          <TabsTrigger value="history" className="flex-none px-3">
            {isMedical ? "Census & Endorsement History" : "Risk Note Versions"}
          </TabsTrigger>
          <TabsTrigger value="timeline" className="flex-none px-3">
            Activity & Audit Log
          </TabsTrigger>
          <TabsTrigger value="documents" className="flex-none px-3">
            Documents
          </TabsTrigger>
        </TabsList>

        {/* TAB 1: OVERVIEW */}
        <TabsContent value="overview" className="pt-6">
          <div className="flex flex-col gap-6 max-w-5xl mx-auto">
            {isMedical ? (
              <MedicalPolicyView
                policy={policy as EnhancedPolicy}
                client={client}
                latestRiskNote={latestRiskNote as EnhancedRiskNote}
                onEndorseCensus={handleEndorse}
              />
            ) : (
              <>
                {/* Policy Schedule Header & Primary Actions */}
                <div
                  data-testid="policy-schedule-strip"
                  className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-4 py-3 rounded-xl border border-border/80 bg-card shadow-xs"
                >
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-mono font-bold text-muted-foreground uppercase tracking-wider">
                        Official Policy Schedule
                      </span>
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold border ${
                          latestRiskNote?.status === "Draft"
                            ? "bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/30"
                            : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/30"
                        }`}
                      >
                        {latestRiskNote?.status || "Final"}
                      </span>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      Ref:{" "}
                      <span className="font-mono font-medium text-foreground">
                        {latestRiskNote?.risk_note_number || "DRAFT"}
                      </span>
                      {latestRiskNote?.coverage_start &&
                        latestRiskNote?.coverage_end && (
                          <span>
                            {" "}
                            &bull; Term: {latestRiskNote.coverage_start} to{" "}
                            {latestRiskNote.coverage_end}
                          </span>
                        )}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleViewRiskNote()}
                      disabled={!latestRiskNote?.id}
                      className="gap-2 h-8 cursor-pointer text-xs font-semibold"
                    >
                      <FileText className="size-4" />
                      <span>View Schedule</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      className="gap-2 h-9 text-xs cursor-pointer"
                      onClick={() => {
                        if (!client?.email) {
                          alert("No email address registered for this client.")
                          return
                        }
                        const subject = encodeURIComponent(
                          `Policy ${policy.policy_number} - ${displayName}`,
                        )
                        const body = encodeURIComponent(
                          `Dear ${client.name},\n\nPlease find attached details for your policy ${policy.policy_number}.\n\nCoverage Period: ${latestRiskNote?.coverage_start || ""} to ${latestRiskNote?.coverage_end || ""}\n\nKind regards,\n${agencyName}`,
                        )
                        window.location.href = `mailto:${client.email}?subject=${subject}&body=${body}`
                      }}
                    >
                      <Mail className="size-4" />
                      <span>Email Client</span>
                    </Button>
                  </div>
                </div>

                {/* Key Figures Summary Strip */}
                <div
                  data-testid="policy-summary-strip"
                  className="rounded-xl border border-border/80 bg-card shadow-xs grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 divide-y sm:divide-y-0 sm:divide-x divide-border/80"
                >
                  <div className="p-4 space-y-1">
                    <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider block">
                      Sum Insured
                    </span>
                    <p className="text-lg font-bold font-mono tabular-nums text-foreground">
                      {rawSum > 0 ? formatCurrency(rawSum) : "—"}
                    </p>
                    <span className="text-[11px] text-muted-foreground block truncate">
                      {policy.product?.class_of_insurance || "Agreed Value"}
                    </span>
                  </div>

                  <div className="p-4 space-y-1">
                    <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider block">
                      Net Premium
                    </span>
                    <p className="text-lg font-bold font-mono tabular-nums text-foreground">
                      {latestRiskNote?.net_premium != null
                        ? formatCurrency(latestRiskNote.net_premium)
                        : "—"}
                    </p>
                    <span className="text-[11px] text-muted-foreground block truncate">
                      {latestRiskNote?.total_amount != null
                        ? `Total Payable: ${formatCurrency(latestRiskNote.total_amount)}`
                        : "Excludes statutory levies"}
                    </span>
                  </div>

                  <div className="p-4 space-y-1">
                    <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider block">
                      Invoice Balance
                    </span>
                    <p className="text-lg font-bold font-mono tabular-nums text-foreground">
                      {invoice ? (
                        isSettled ? (
                          <span className="text-emerald-600 dark:text-emerald-400">
                            Settled in Full
                          </span>
                        ) : (
                          formatCurrency(balanceDue)
                        )
                      ) : (
                        "Pending"
                      )}
                    </p>
                    <span className="text-[11px] text-muted-foreground block truncate">
                      {invoice
                        ? `Invoice #${invoice.invoice_number}`
                        : "Unbilled"}
                    </span>
                  </div>

                  <div className="p-4 space-y-1">
                    <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider block">
                      Policy Expiry
                    </span>
                    <p
                      className={`text-lg font-bold tracking-tight ${
                        daysToExpiry <= 14
                          ? "text-rose-600 dark:text-rose-400"
                          : daysToExpiry <= 30
                            ? "text-amber-600 dark:text-amber-400"
                            : "text-foreground"
                      }`}
                    >
                      {daysToExpiry > 0
                        ? `${daysToExpiry} days left`
                        : daysToExpiry === 0
                          ? "Expires today"
                          : "Expired"}
                    </p>
                    <span className="text-[11px] text-muted-foreground block truncate">
                      {expiryDateStr
                        ? `Expires: ${expiryDateStr}`
                        : "No expiry date"}
                    </span>
                  </div>
                </div>

                {/* Draft Risk Note Alert if present */}
                {(latestRiskNote as any)?.status === "Draft" && (
                  <div className="bg-amber-500/10 border border-amber-500/30 p-4 rounded-xl flex items-center justify-between shadow-sm text-xs">
                    <div className="flex items-center gap-3">
                      <div className="bg-amber-500 text-white p-2 rounded-lg">
                        <FileDown className="size-4" />
                      </div>
                      <div>
                        <p className="font-bold text-amber-900 dark:text-amber-200">
                          Draft Risk Note Detected
                        </p>
                        <p className="text-amber-700 dark:text-amber-300">
                          This {latestRiskNote?.transaction_type} has not been
                          finalized yet.
                        </p>
                      </div>
                    </div>
                    <Button
                      size="sm"
                      className="gap-2 font-medium cursor-pointer"
                      onClick={handleEndorse}
                    >
                      Populate & Issue
                    </Button>
                  </div>
                )}

                {/* Vehicle Asset Card for Motor policies */}
                {(isMotor || vehicle) && <VehicleAssetCard vehicle={vehicle} />}
              </>
            )}
          </div>
        </TabsContent>

        {/* TAB 2: TERMS & EFFECTIVE COVER */}
        <TabsContent value="terms" className="pt-6">
          <PolicyTermsTab
            policyId={policy.id}
            currentPolicyNumber={policy.policy_number}
          />
        </TabsContent>

        {/* TAB 3: HISTORY (Risk Notes) */}
        <TabsContent value="history" className="pt-6">
          <div className="max-w-5xl mx-auto space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b pb-4">
              <div>
                <h3 className="text-lg font-bold text-foreground">
                  Transaction & Schedule History
                </h3>
                <p className="text-xs text-muted-foreground font-medium">
                  Authoritative risk notes, endorsements, and coverage schedules
                </p>
              </div>
              <span className="text-xs font-mono text-muted-foreground">
                {riskNotes.length}{" "}
                {riskNotes.length === 1 ? "record" : "records"}
              </span>
            </div>

            <DataTable
              columns={getRiskNoteColumns((rn) =>
                handleViewRiskNote(rn.id, "risknote"),
              )}
              data={riskNotes}
              searchPlaceholder="Search risk notes..."
            />
          </div>
        </TabsContent>

        {/* TAB 3: ACTIVITY TIMELINE */}
        <TabsContent value="timeline" className="pt-6">
          <div className="max-w-4xl mx-auto">
            <ActivityTimeline clientId={client.id} policyId={policy.id} />
          </div>
        </TabsContent>

        {/* TAB 4: DOCUMENTS */}
        <TabsContent value="documents" className="pt-6">
          <DocumentManager
            entityId={policyId}
            entityType="Policy"
            title="Policy Support Documents"
          />
        </TabsContent>
      </Tabs>

      {/* Risk Note Form Dialog (Renewals/Endorsements) */}
      <Dialog open={riskNoteFormOpen} onOpenChange={setRiskNoteFormOpen}>
        <DialogContent className="sm:max-w-[500px] max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              {transactionType} for Policy {policy.policy_number}
            </DialogTitle>
            <DialogDescription>
              Create a new financial transaction for this policy.
            </DialogDescription>
          </DialogHeader>
          <EndorsementForm
            policyId={policyId}
            onSuccess={() => setRiskNoteFormOpen(false)}
            onCancel={() => setRiskNoteFormOpen(false)}
          />
        </DialogContent>
      </Dialog>

      {/* Renewal Workspace Sheet */}
      <RenewalTransitionSheet
        renewalId={activeRenewal?.id}
        policyId={policy.id}
        clientName={client.name}
        isOpen={renewalSheetOpen}
        onOpenChange={setRenewalSheetOpen}
      />

      {/* Outbound A4 Document Engine Drawer */}
      <DocumentPreviewDrawer
        isOpen={previewDrawerOpen}
        onOpenChange={(open) => {
          setPreviewDrawerOpen(open)
          if (!open) {
            setSelectedRiskNote(null)
          }
        }}
        target={
          selectedRiskNote || latestRiskNote
            ? {
                kind: "risk_note",
                riskNote: (selectedRiskNote ||
                  latestRiskNote) as EnhancedRiskNote,
                client,
                policy: policy as EnhancedPolicy,
              }
            : null
        }
        onEditDraft={handleEndorse}
      />
    </div>
  )
}
