import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  AlertTriangle,
  Ban,
  CalendarCheck2,
  History,
  Repeat,
} from "lucide-react"
import { useState } from "react"
import { type ApiError, PoliciesService, ProductsService } from "@/client"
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
import useCustomToast from "@/hooks/useCustomToast"
import { formatCurrency } from "@/utils"

interface PolicyTermsTabProps {
  policyId: string
  currentPolicyNumber: string
}

export function PolicyTermsTab({
  policyId,
  currentPolicyNumber,
}: PolicyTermsTabProps) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const todayStr = new Date().toISOString().slice(0, 10)
  const [asOfDate, setAsOfDate] = useState(todayStr)

  const [newPolicyNumber, setNewPolicyNumber] = useState(currentPolicyNumber)
  const [numberChangeReason, setNumberChangeReason] = useState("")

  const [cancelReason, setCancelReason] = useState(
    "Client requested cancellation",
  )
  const [cancelAuthority, setCancelAuthority] = useState(
    "Client instruction & insurer endorsement",
  )
  const [cancelEffectiveDate, setCancelEffectiveDate] = useState(todayStr)

  const [switchProductId, setSwitchProductId] = useState("")
  const [switchPolicyNumber, setSwitchPolicyNumber] = useState("")
  const [switchStart, setSwitchStart] = useState(todayStr)
  const [switchEnd, setSwitchEnd] = useState("")

  const { data: termsData } = useQuery({
    queryKey: ["policy-terms", policyId],
    queryFn: async () =>
      (await PoliciesService.readPolicyTerms({ path: { id: policyId } })).data,
  })

  const { data: effectiveCover } = useQuery({
    queryKey: ["policy-effective-cover", policyId, asOfDate],
    queryFn: async () =>
      (
        await PoliciesService.readEffectiveCover({
          path: { id: policyId },
          query: { as_of: asOfDate },
        })
      ).data,
    enabled: Boolean(asOfDate),
  })

  const { data: productsData } = useQuery({
    queryKey: ["products", { skip: 0, limit: 200 }],
    queryFn: async () =>
      (await ProductsService.readProducts({ query: { skip: 0, limit: 200 } }))
        .data,
  })

  const invalidateAll = () => {
    queryClient.invalidateQueries({ queryKey: ["policy-terms", policyId] })
    queryClient.invalidateQueries({
      queryKey: ["policy-effective-cover", policyId],
    })
    queryClient.invalidateQueries({ queryKey: ["policies", policyId] })
    queryClient.invalidateQueries({ queryKey: ["policies"] })
  }

  const changeNumberMutation = useMutation({
    mutationFn: async () =>
      (
        await PoliciesService.changePolicyNumber({
          path: { id: policyId },
          body: {
            new_policy_number: newPolicyNumber.trim(),
            reason: numberChangeReason.trim() || null,
          },
        })
      ).data,
    onSuccess: () => {
      invalidateAll()
      showSuccessToast(
        "Policy number updated with identifier history preserved.",
      )
    },
    onError: (err: ApiError) => {
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to update policy number",
      )
    },
  })

  const cancelTermMutation = useMutation({
    mutationFn: async (termId: string) =>
      (
        await PoliciesService.cancelPolicyTerm({
          path: { id: policyId, term_id: termId },
          body: {
            effective_date: cancelEffectiveDate,
            scope: "full",
            reason: cancelReason.trim(),
            authority: cancelAuthority.trim(),
          },
        })
      ).data,
    onSuccess: () => {
      invalidateAll()
      showSuccessToast(
        "Policy term cancelled cleanly (without fake Risk Note).",
      )
    },
    onError: (err: ApiError) => {
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to cancel term",
      )
    },
  })

  const carrierSwitchMutation = useMutation({
    mutationFn: async () =>
      (
        await PoliciesService.carrierSwitchPolicy({
          path: { id: policyId },
          body: {
            new_product_id: switchProductId,
            new_policy_number: switchPolicyNumber.trim() || null,
            coverage_start: switchStart,
            coverage_end: switchEnd,
          },
        })
      ).data,
    onSuccess: () => {
      invalidateAll()
      showSuccessToast(
        "Linked successor policy opened under new insurer/product.",
      )
    },
    onError: (err: ApiError) => {
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to switch carrier",
      )
    },
  })

  const terms = termsData?.data ?? []

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <Card>
        <CardHeader className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <CardTitle className="text-base flex items-center gap-2">
              <CalendarCheck2 className="size-4 text-primary" />
              Authoritative Effective Cover Lookup
            </CardTitle>
            <p className="text-xs text-muted-foreground mt-1">
              Evaluates confirmed PolicyTerms only — separates future terms and
              detects gaps or overlaps.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Label htmlFor="effective-as-of" className="text-xs">
              As of Date
            </Label>
            <Input
              id="effective-as-of"
              type="date"
              value={asOfDate}
              onChange={(e) => setAsOfDate(e.target.value)}
              className="h-8 w-40 text-xs font-mono"
            />
          </div>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {effectiveCover && (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <Badge
                  variant={
                    effectiveCover.is_covered ? "default" : "destructive"
                  }
                >
                  {effectiveCover.is_covered
                    ? "Covered on Date"
                    : "Not Covered on Date"}
                </Badge>
                {effectiveCover.active_term && (
                  <span className="font-mono text-muted-foreground">
                    Term #{effectiveCover.active_term.term_number} (
                    {effectiveCover.active_term.coverage_start} to{" "}
                    {effectiveCover.active_term.coverage_end})
                  </span>
                )}
                {(effectiveCover.future_terms?.length ?? 0) > 0 && (
                  <Badge variant="outline">
                    Future confirmed terms:{" "}
                    {effectiveCover.future_terms?.length}
                  </Badge>
                )}
              </div>
              {(effectiveCover.anomalies?.length ?? 0) > 0 && (
                <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 space-y-1">
                  {effectiveCover.anomalies?.map((anom, i) => (
                    <div
                      key={i}
                      className="flex items-center gap-2 text-amber-800 dark:text-amber-300"
                    >
                      <AlertTriangle className="size-3.5 shrink-0" />
                      <span>
                        <strong className="uppercase">{anom.kind}</strong>:{" "}
                        {anom.start_date} to {anom.end_date} (
                        {anom.term_ids.length} terms)
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <History className="size-4 text-primary" />
            Confirmed &amp; Historical Policy Terms ({terms.length})
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {terms.length === 0 ? (
            <p className="text-xs text-muted-foreground py-4 text-center">
              No PolicyTerm records recorded for this policy yet.
            </p>
          ) : (
            <div className="space-y-2">
              {terms.map((t) => (
                <div
                  key={t.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 text-xs"
                >
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold">
                        Term #{t.term_number}
                      </span>
                      <Badge
                        variant={
                          t.status === "confirmed" ? "default" : "secondary"
                        }
                      >
                        {t.status}
                      </Badge>
                      <span className="text-muted-foreground">
                        ({t.source_type})
                      </span>
                    </div>
                    <div className="font-mono text-muted-foreground">
                      {t.coverage_start} to {t.coverage_end}
                      {t.source_reference
                        ? ` · Ref: ${t.source_reference}`
                        : ""}
                    </div>
                  </div>
                  <div className="flex items-center gap-4">
                    <div className="text-right font-mono tabular-nums">
                      <div className="font-semibold">
                        {t.total_premium != null
                          ? formatCurrency(Number(t.total_premium))
                          : "—"}
                      </div>
                      <div className="text-[11px] text-muted-foreground">
                        Sum Insured:{" "}
                        {t.sum_insured != null
                          ? formatCurrency(Number(t.sum_insured))
                          : "—"}
                      </div>
                    </div>
                    {t.status === "confirmed" && (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="h-7 text-xs gap-1 text-destructive border-destructive/40"
                        disabled={cancelTermMutation.isPending}
                        onClick={() => cancelTermMutation.mutate(t.id)}
                      >
                        <Ban className="size-3" />
                        Cancel Term
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 rounded-lg border p-3 bg-muted/20 text-xs">
            <Input
              type="date"
              value={cancelEffectiveDate}
              onChange={(e) => setCancelEffectiveDate(e.target.value)}
              className="h-8 text-xs font-mono"
              aria-label="Cancellation effective date"
            />
            <Input
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
              placeholder="Cancellation reason"
              className="h-8 text-xs"
              aria-label="Cancellation reason"
            />
            <Input
              value={cancelAuthority}
              onChange={(e) => setCancelAuthority(e.target.value)}
              placeholder="Cancellation authority"
              className="h-8 text-xs"
              aria-label="Cancellation authority"
            />
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">
              Update Policy Number (Preserve History)
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <Input
              value={newPolicyNumber}
              onChange={(e) => setNewPolicyNumber(e.target.value)}
              placeholder="New carrier policy number"
              className="h-8 text-xs font-mono"
            />
            <Input
              value={numberChangeReason}
              onChange={(e) => setNumberChangeReason(e.target.value)}
              placeholder="Reason (e.g. Insurer renewal renumbering)"
              className="h-8 text-xs"
            />
            <Button
              type="button"
              size="sm"
              disabled={
                !newPolicyNumber.trim() || changeNumberMutation.isPending
              }
              onClick={() => changeNumberMutation.mutate()}
            >
              Save Identifier History
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-sm flex items-center gap-1.5">
              <Repeat className="size-4 text-primary" />
              Carrier Switch (Linked Successor Policy)
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <Select
              value={switchProductId}
              onValueChange={(v) => setSwitchProductId(v ?? "")}
            >
              <SelectTrigger className="h-8 text-xs">
                <SelectValue placeholder="Select new insurer product..." />
              </SelectTrigger>
              <SelectContent>
                {(productsData?.data ?? []).map((p) => (
                  <SelectItem key={p.id} value={p.id}>
                    {p.name} ({p.insurer?.name || p.class_of_insurance})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <div className="grid grid-cols-3 gap-2">
              <Input
                value={switchPolicyNumber}
                onChange={(e) => setSwitchPolicyNumber(e.target.value)}
                placeholder="New Policy # (optional)"
                className="h-8 text-xs font-mono"
              />
              <Input
                type="date"
                value={switchStart}
                onChange={(e) => setSwitchStart(e.target.value)}
                className="h-8 text-xs font-mono"
              />
              <Input
                type="date"
                value={switchEnd}
                onChange={(e) => setSwitchEnd(e.target.value)}
                className="h-8 text-xs font-mono"
              />
            </div>
            <Button
              type="button"
              size="sm"
              disabled={
                !switchProductId ||
                !switchStart ||
                !switchEnd ||
                carrierSwitchMutation.isPending
              }
              onClick={() => carrierSwitchMutation.mutate()}
            >
              Open Successor Policy
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
