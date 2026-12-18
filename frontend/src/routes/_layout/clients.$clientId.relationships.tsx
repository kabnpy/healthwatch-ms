import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Link2, Plus, ShieldAlert, ShieldCheck, Trash2 } from "lucide-react"
import { useState } from "react"
import {
  type ApiError,
  ClientsService,
  type KycStatus,
  type PartyRelationshipRole,
} from "@/client"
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
import { useClients } from "@/hooks/useClients"
import useCustomToast from "@/hooks/useCustomToast"

export const Route = createFileRoute(
  "/_layout/clients/$clientId/relationships",
)({
  component: ClientRelationshipsAndKycPage,
})

const RELATIONSHIP_ROLES: PartyRelationshipRole[] = [
  "director",
  "contact",
  "policyholder",
  "insured",
  "dependant",
  "member",
  "payer",
  "interested_party",
]

const KYC_STATUSES: KycStatus[] = [
  "missing",
  "collected",
  "verified",
  "rejected",
  "expired",
]

function ClientRelationshipsAndKycPage() {
  const { clientId } = Route.useParams()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { data: clientsData } = useClients(0, 200)

  const [relatedClientId, setRelatedClientId] = useState("")
  const [role, setRole] = useState<PartyRelationshipRole>("director")
  const [notes, setNotes] = useState("")

  const [reqCode, setReqCode] = useState("KRA_PIN_CERT")
  const [reqLabel, setReqLabel] = useState("KRA PIN Certificate")
  const [requiredFor, setRequiredFor] = useState("placement")

  const { data: relationships } = useQuery({
    queryKey: ["client-relationships", clientId],
    queryFn: async () =>
      (await ClientsService.readClientRelationships({ path: { id: clientId } }))
        .data,
  })

  const {
    data: kycItems,
    error: kycError,
    isError: isKycError,
  } = useQuery({
    queryKey: ["client-kyc", clientId],
    queryFn: async () =>
      (await ClientsService.readClientKyc({ path: { id: clientId } })).data,
    retry: false,
  })

  const { data: kycReadiness } = useQuery({
    queryKey: ["client-kyc-readiness", clientId],
    queryFn: async () =>
      (
        await ClientsService.readClientKycReadiness({
          path: { id: clientId },
          query: { action: "placement" },
        })
      ).data,
    enabled: !isKycError,
    retry: false,
  })

  const addRelMutation = useMutation({
    mutationFn: async () =>
      (
        await ClientsService.createClientRelationship({
          path: { id: clientId },
          body: {
            related_client_id: relatedClientId,
            relationship_role: role,
            notes: notes.trim() || null,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["client-relationships", clientId],
      })
      setRelatedClientId("")
      setNotes("")
      showSuccessToast("Party relationship added.")
    },
    onError: (err: ApiError) => {
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          err.message ||
          "Failed to link party",
      )
    },
  })

  const deleteRelMutation = useMutation({
    mutationFn: async (relationshipId: string) =>
      (
        await ClientsService.deleteClientRelationship({
          path: { id: clientId, relationship_id: relationshipId },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({
        queryKey: ["client-relationships", clientId],
      })
      showSuccessToast("Relationship removed.")
    },
  })

  const addKycMutation = useMutation({
    mutationFn: async () =>
      (
        await ClientsService.createClientKycItem({
          path: { id: clientId },
          body: {
            requirement_code: reqCode.trim(),
            label: reqLabel.trim(),
            required_for_action: requiredFor,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["client-kyc", clientId] })
      queryClient.invalidateQueries({
        queryKey: ["client-kyc-readiness", clientId],
      })
      showSuccessToast("KYC requirement added.")
    },
    onError: (err: ApiError) => {
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to create KYC item",
      )
    },
  })

  const updateKycMutation = useMutation({
    mutationFn: async ({
      itemId,
      status,
    }: {
      itemId: string
      status: KycStatus
    }) =>
      (
        await ClientsService.updateClientKycItem({
          path: { id: clientId, item_id: itemId },
          body: {
            status,
            rejection_reason:
              status === "rejected" ? "Incomplete or illegible document" : null,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["client-kyc", clientId] })
      queryClient.invalidateQueries({
        queryKey: ["client-kyc-readiness", clientId],
      })
      showSuccessToast("KYC evidence status updated.")
    },
    onError: (err: ApiError) => {
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to update KYC item",
      )
    },
  })

  const kycForbidden = (kycError as ApiError | null)?.response?.status === 403
  const otherClients = (clientsData?.data ?? []).filter(
    (c) => c.id !== clientId,
  )

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="text-base flex items-center gap-2">
              <Link2 className="size-4 text-primary" />
              Linked Parties &amp; Roles
            </CardTitle>
            <p className="text-xs text-muted-foreground mt-1">
              Directors, dependants, members, payers, and contacts without
              pooling financial balances.
            </p>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 rounded-lg border p-3 bg-muted/20">
            <div className="space-y-1">
              <Label className="text-xs">Related Party</Label>
              <Select
                value={relatedClientId}
                onValueChange={(v) => setRelatedClientId(v ?? "")}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue placeholder="Select client..." />
                </SelectTrigger>
                <SelectContent>
                  {otherClients.map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label className="text-xs">Role</Label>
              <Select
                value={role}
                onValueChange={(v) => setRole(v as PartyRelationshipRole)}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {RELATIONSHIP_ROLES.map((r) => (
                    <SelectItem key={r} value={r}>
                      {r}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="flex items-end gap-2">
              <Input
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Notes (optional)"
                className="h-8 text-xs"
              />
              <Button
                type="button"
                size="sm"
                className="h-8 shrink-0"
                disabled={!relatedClientId || addRelMutation.isPending}
                onClick={() => addRelMutation.mutate()}
              >
                <Plus className="size-3.5" />
              </Button>
            </div>
          </div>

          <div className="space-y-2">
            {(relationships?.data ?? []).length === 0 ? (
              <p className="text-xs text-muted-foreground py-4 text-center">
                No linked parties recorded.
              </p>
            ) : (
              relationships?.data.map((rel) => (
                <div
                  key={rel.id}
                  className="flex items-center justify-between rounded-lg border px-3 py-2 text-xs"
                >
                  <div>
                    <div className="font-semibold">
                      {rel.related_client_name || rel.related_client_id}
                    </div>
                    <div className="text-muted-foreground">
                      Role:{" "}
                      <span className="font-medium text-foreground">
                        {rel.relationship_role}
                      </span>
                      {rel.notes ? ` · ${rel.notes}` : ""}
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label="Remove relationship"
                    className="h-7 w-7 text-destructive"
                    onClick={() => deleteRelMutation.mutate(rel.id)}
                  >
                    <Trash2 className="size-3.5" />
                  </Button>
                </div>
              ))
            )}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle className="text-base flex items-center gap-2">
              <ShieldCheck className="size-4 text-primary" />
              KYC Compliance &amp; Evidence
            </CardTitle>
            <p className="text-xs text-muted-foreground mt-1">
              Track missing, collected, rejected, verified, and expired evidence
              items.
            </p>
          </div>
          {kycReadiness && (
            <Badge variant={kycReadiness.ready ? "default" : "destructive"}>
              {kycReadiness.ready
                ? "Ready for Placement"
                : "KYC Blocking Issues"}
            </Badge>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          {kycForbidden ? (
            <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-xs flex items-center gap-2">
              <ShieldAlert className="size-4 text-amber-600 shrink-0" />
              <span>
                You do not hold KYC access permission for this client. Request
                KYC clearance from an Administrator.
              </span>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 rounded-lg border p-3 bg-muted/20">
                <Input
                  value={reqCode}
                  onChange={(e) => setReqCode(e.target.value)}
                  placeholder="Code (e.g. CERT_INC)"
                  className="h-8 text-xs font-mono"
                />
                <Input
                  value={reqLabel}
                  onChange={(e) => setReqLabel(e.target.value)}
                  placeholder="Document Label"
                  className="h-8 text-xs"
                />
                <div className="flex items-center gap-2">
                  <Select
                    value={requiredFor}
                    onValueChange={(v) => setRequiredFor(v ?? "placement")}
                  >
                    <SelectTrigger className="h-8 text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="placement">Placement</SelectItem>
                      <SelectItem value="renewal">Renewal</SelectItem>
                      <SelectItem value="claim">Claim</SelectItem>
                    </SelectContent>
                  </Select>
                  <Button
                    type="button"
                    size="sm"
                    className="h-8 shrink-0"
                    disabled={
                      !reqCode.trim() ||
                      !reqLabel.trim() ||
                      addKycMutation.isPending
                    }
                    onClick={() => addKycMutation.mutate()}
                  >
                    Add
                  </Button>
                </div>
              </div>

              <div className="space-y-2">
                {(kycItems?.data ?? []).length === 0 ? (
                  <p className="text-xs text-muted-foreground py-4 text-center">
                    No KYC requirements recorded yet.
                  </p>
                ) : (
                  kycItems?.data.map((item) => (
                    <div
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs"
                    >
                      <div>
                        <div className="font-semibold">
                          {item.label}{" "}
                          <span className="font-mono text-[11px] text-muted-foreground">
                            ({item.requirement_code})
                          </span>
                        </div>
                        <div className="text-muted-foreground">
                          Gate: {item.required_for_action} · Effective status:{" "}
                          <span className="font-medium text-foreground">
                            {item.effective_status}
                          </span>
                        </div>
                      </div>
                      <Select
                        value={item.effective_status}
                        onValueChange={(nextStatus) =>
                          updateKycMutation.mutate({
                            itemId: item.id,
                            status: nextStatus as KycStatus,
                          })
                        }
                      >
                        <SelectTrigger className="h-7 w-32 text-xs">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {KYC_STATUSES.map((s) => (
                            <SelectItem key={s} value={s}>
                              {s}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  ))
                )}
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
