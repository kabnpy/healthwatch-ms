import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Plus, ShieldAlert, ShieldCheck } from "lucide-react"
import { useState } from "react"
import {
  type ApiError,
  type ClaimStatus,
  ClaimsService,
  PoliciesService,
} from "@/client"
import { EmptyState } from "@/components/Common/EmptyState"
import { PageHeader } from "@/components/Common/PageHeader"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useAuth from "@/hooks/useAuth"
import useCustomToast from "@/hooks/useCustomToast"
import { formatCurrency } from "@/utils"

export const Route = createFileRoute("/_layout/claims")({
  component: ClaimsPage,
  head: () => ({
    meta: [{ title: "Claims Register - Insurance Agency" }],
  }),
})

const CLAIM_STATUSES: ClaimStatus[] = [
  "intimated",
  "documents_pending",
  "adjuster_appointed",
  "repairs_authorized",
  "discharge_voucher",
  "settled",
  "declined",
  "closed",
]

function ClaimsPage() {
  const queryClient = useQueryClient()
  const { user: currentUser } = useAuth()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const todayStr = new Date().toISOString().slice(0, 10)

  const [policyId, setPolicyId] = useState("")
  const [claimNumber, setClaimNumber] = useState("")
  const [dateOfLoss, setDateOfLoss] = useState(todayStr)
  const [reserveAmount, setReserveAmount] = useState("50000.00")
  const [description, setDescription] = useState("")

  const { data: policiesData } = useQuery({
    queryKey: ["policies", { skip: 0, limit: 200 }],
    queryFn: async () =>
      (await PoliciesService.readPolicies({ query: { skip: 0, limit: 200 } }))
        .data,
  })

  const { data: claimsData } = useQuery({
    queryKey: ["claims-register"],
    queryFn: async () =>
      (await ClaimsService.readClaims({ query: { skip: 0, limit: 200 } })).data,
  })

  const createClaimMutation = useMutation({
    mutationFn: async () =>
      (
        await ClaimsService.createClaim({
          body: {
            policy_id: policyId,
            claim_number: claimNumber.trim(),
            date_of_loss: dateOfLoss,
            reserve_amount: reserveAmount,
            description: description.trim(),
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["claims-register"] })
      setClaimNumber("")
      setDescription("")
      showSuccessToast("Claim recorded against PolicyTerm at date of loss.")
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to create claim",
      ),
  })

  const updateClaimMutation = useMutation({
    mutationFn: async ({ id, status }: { id: string; status: ClaimStatus }) =>
      (
        await ClaimsService.updateClaim({
          path: { id },
          body: {
            status,
            ...(status === "declined"
              ? { insurer_decision: "Declined by underwriter" }
              : {}),
            ...(status === "closed"
              ? { closure_outcome: "Closed after settlement/review" }
              : {}),
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["claims-register"] })
      showSuccessToast("Claim lifecycle updated.")
    },
    onError: (err: ApiError) =>
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to update claim",
      ),
  })

  const policyMap = new Map((policiesData?.data ?? []).map((p) => [p.id, p]))

  return (
    <div className="flex flex-col gap-6 pb-12">
      <PageHeader
        eyebrow="Claims Advocacy & Servicing"
        title="Claims Register"
        subtitle="Record claims against policy terms effective on the date of loss, schedule follow-ups, and track insurer decisions."
      />

      {!currentUser?.can_access_medical && !currentUser?.is_superuser && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs flex items-center gap-2">
          <ShieldAlert className="size-4 text-amber-600 shrink-0" />
          <span>
            Medical policy claims are restricted by agency privacy controls and
            excluded from this view for your account.
          </span>
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-sm">
            Log New Claim (Term-at-Loss Resolved)
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-6 gap-2">
          <Select value={policyId} onValueChange={(v) => setPolicyId(v ?? "")}>
            <SelectTrigger className="h-8 text-xs sm:col-span-2">
              <SelectValue placeholder="Select policy..." />
            </SelectTrigger>
            <SelectContent>
              {(policiesData?.data ?? []).map((p) => (
                <SelectItem key={p.id} value={p.id}>
                  {p.policy_number} ({p.product?.name || "Policy"})
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Input
            value={claimNumber}
            onChange={(e) => setClaimNumber(e.target.value)}
            placeholder="Claim Ref # (e.g. CLM-2026-01)"
            className="h-8 text-xs font-mono"
          />
          <Input
            type="date"
            value={dateOfLoss}
            onChange={(e) => setDateOfLoss(e.target.value)}
            className="h-8 text-xs font-mono"
          />
          <Input
            value={reserveAmount}
            onChange={(e) => setReserveAmount(e.target.value)}
            placeholder="Reserve KES"
            className="h-8 text-xs font-mono text-right"
          />
          <div className="flex items-center gap-2">
            <Input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Loss description..."
              className="h-8 text-xs"
            />
            <Button
              type="button"
              size="sm"
              className="h-8 shrink-0 gap-1"
              disabled={
                !policyId ||
                !claimNumber.trim() ||
                !description.trim() ||
                createClaimMutation.isPending
              }
              onClick={() => createClaimMutation.mutate()}
            >
              <Plus className="size-3.5" />
              Log
            </Button>
          </div>
        </CardContent>
      </Card>

      {(claimsData?.data ?? []).length === 0 ? (
        <EmptyState
          title="No accessible claims recorded"
          description="Log a claim above to bind it against its effective PolicyTerm."
          icon={ShieldCheck}
        />
      ) : (
        <div className="space-y-2 text-xs">
          {claimsData?.data.map((claim) => {
            const pol = policyMap.get(claim.policy_id)
            return (
              <Card key={claim.id}>
                <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div className="space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-bold">
                        {claim.claim_number}
                      </span>
                      <Badge variant="outline">{claim.status}</Badge>
                      <span className="text-muted-foreground">
                        Policy: {pol?.policy_number || claim.policy_id}
                      </span>
                      <span className="font-mono text-muted-foreground">
                        Loss Date: {claim.date_of_loss}
                      </span>
                    </div>
                    <p>{claim.description}</p>
                  </div>

                  <div className="flex items-center gap-4">
                    <div className="text-right font-mono tabular-nums">
                      <div className="font-semibold">
                        Reserve:{" "}
                        {formatCurrency(Number(claim.reserve_amount ?? 0))}
                      </div>
                      {claim.settled_amount != null && (
                        <div className="text-[11px] text-emerald-600 dark:text-emerald-400">
                          Settled:{" "}
                          {formatCurrency(Number(claim.settled_amount))}
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-2">
                      <Label className="sr-only">Update Claim Status</Label>
                      <Select
                        value={claim.status}
                        onValueChange={(nextStatus) =>
                          updateClaimMutation.mutate({
                            id: claim.id,
                            status: nextStatus as ClaimStatus,
                          })
                        }
                      >
                        <SelectTrigger className="h-7 w-40 text-xs">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {CLAIM_STATUSES.map((st) => (
                            <SelectItem key={st} value={st}>
                              {st.replace(/_/g, " ")}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>
                </CardContent>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
