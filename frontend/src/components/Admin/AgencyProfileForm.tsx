import { useEffect, useState } from "react"

import type { AgencyProfileUpdate } from "@/client"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Field, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  useAgencyProfile,
  useUpdateAgencyProfile,
} from "@/hooks/useAgencyProfile"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export function AgencyProfileForm() {
  const { data: profile, isLoading } = useAgencyProfile()
  const updateProfile = useUpdateAgencyProfile()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const [form, setForm] = useState<AgencyProfileUpdate>({
    agency_name: "",
    legal_name: "",
    tagline: "",
    physical_address: "",
    postal_address: "",
    phone: "",
    email: "",
    accounts_email: "",
    operations_email: "",
    kra_pin: "",
    ira_registration: "",
    mpesa_paybill: "",
    bank_name: "",
    bank_branch: "",
    bank_account_name: "",
    bank_account_number: "",
    bank_swift_code: "",
    risk_note_prefix: "RN",
    invoice_prefix: "INV",
    credit_note_prefix: "CN",
    quotation_prefix: "QT",
    claim_prefix: "CLM",
    receipt_prefix: "RCP",
    default_reminder_days: 30,
  })

  useEffect(() => {
    if (!profile) return
    setForm({
      agency_name: profile.agency_name ?? "",
      legal_name: profile.legal_name ?? "",
      tagline: profile.tagline ?? "",
      physical_address: profile.physical_address ?? "",
      postal_address: profile.postal_address ?? "",
      phone: profile.phone ?? "",
      email: profile.email ?? "",
      accounts_email: profile.accounts_email ?? "",
      operations_email: profile.operations_email ?? "",
      kra_pin: profile.kra_pin ?? "",
      ira_registration: profile.ira_registration ?? "",
      mpesa_paybill: profile.mpesa_paybill ?? "",
      bank_name: profile.bank_name ?? "",
      bank_branch: profile.bank_branch ?? "",
      bank_account_name: profile.bank_account_name ?? "",
      bank_account_number: profile.bank_account_number ?? "",
      bank_swift_code: profile.bank_swift_code ?? "",
      risk_note_prefix: profile.risk_note_prefix ?? "RN",
      invoice_prefix: profile.invoice_prefix ?? "INV",
      credit_note_prefix: profile.credit_note_prefix ?? "CN",
      quotation_prefix: profile.quotation_prefix ?? "QT",
      claim_prefix: profile.claim_prefix ?? "CLM",
      receipt_prefix: profile.receipt_prefix ?? "RCP",
      default_reminder_days: profile.default_reminder_days ?? 30,
    })
  }, [profile])

  const setField = <K extends keyof AgencyProfileUpdate>(
    key: K,
    value: AgencyProfileUpdate[K],
  ) => {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    updateProfile.mutate(form, {
      onSuccess: () => {
        showSuccessToast("Agency profile updated")
      },
      onError: handleError.bind(showErrorToast),
    })
  }

  if (isLoading) {
    return (
      <p className="text-sm text-muted-foreground">Loading agency profile...</p>
    )
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Identity &amp; Regulatory</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Field>
            <FieldLabel htmlFor="agency-name">Agency Name</FieldLabel>
            <Input
              id="agency-name"
              value={form.agency_name ?? ""}
              onChange={(e) => setField("agency_name", e.target.value)}
              required
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="legal-name">Legal Name</FieldLabel>
            <Input
              id="legal-name"
              value={form.legal_name ?? ""}
              onChange={(e) => setField("legal_name", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="tagline">Tagline</FieldLabel>
            <Input
              id="tagline"
              value={form.tagline ?? ""}
              onChange={(e) => setField("tagline", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="kra-pin">KRA PIN</FieldLabel>
            <Input
              id="kra-pin"
              className="font-mono"
              value={form.kra_pin ?? ""}
              onChange={(e) => setField("kra_pin", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="ira-reg">IRA Registration</FieldLabel>
            <Input
              id="ira-reg"
              className="font-mono"
              value={form.ira_registration ?? ""}
              onChange={(e) => setField("ira_registration", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="phone">Phone</FieldLabel>
            <Input
              id="phone"
              value={form.phone ?? ""}
              onChange={(e) => setField("phone", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="physical-address">Physical Address</FieldLabel>
            <Input
              id="physical-address"
              value={form.physical_address ?? ""}
              onChange={(e) => setField("physical_address", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="postal-address">Postal Address</FieldLabel>
            <Input
              id="postal-address"
              value={form.postal_address ?? ""}
              onChange={(e) => setField("postal_address", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="ops-email">Operations Email</FieldLabel>
            <Input
              id="ops-email"
              type="email"
              value={form.operations_email ?? ""}
              onChange={(e) => setField("operations_email", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="acct-email">Accounts Email</FieldLabel>
            <Input
              id="acct-email"
              type="email"
              value={form.accounts_email ?? ""}
              onChange={(e) => setField("accounts_email", e.target.value)}
            />
          </Field>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">
            Document Numbering &amp; Reminders
          </CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-3">
          <Field>
            <FieldLabel htmlFor="rn-prefix">Risk Note Prefix</FieldLabel>
            <Input
              id="rn-prefix"
              className="font-mono uppercase"
              value={form.risk_note_prefix ?? "RN"}
              onChange={(e) => setField("risk_note_prefix", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="inv-prefix">Invoice Prefix</FieldLabel>
            <Input
              id="inv-prefix"
              className="font-mono uppercase"
              value={form.invoice_prefix ?? "INV"}
              onChange={(e) => setField("invoice_prefix", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="cn-prefix">Credit Note Prefix</FieldLabel>
            <Input
              id="cn-prefix"
              className="font-mono uppercase"
              value={form.credit_note_prefix ?? "CN"}
              onChange={(e) => setField("credit_note_prefix", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="qt-prefix">Quotation Prefix</FieldLabel>
            <Input
              id="qt-prefix"
              className="font-mono uppercase"
              value={form.quotation_prefix ?? "QT"}
              onChange={(e) => setField("quotation_prefix", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="clm-prefix">Claim Prefix</FieldLabel>
            <Input
              id="clm-prefix"
              className="font-mono uppercase"
              value={form.claim_prefix ?? "CLM"}
              onChange={(e) => setField("claim_prefix", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="rcp-prefix">Receipt Prefix</FieldLabel>
            <Input
              id="rcp-prefix"
              className="font-mono uppercase"
              value={form.receipt_prefix ?? "RCP"}
              onChange={(e) => setField("receipt_prefix", e.target.value)}
            />
          </Field>
          <Field>
            <FieldLabel htmlFor="reminder-days">
              Default Reminder Lead Time (Days)
            </FieldLabel>
            <Input
              id="reminder-days"
              type="number"
              min={1}
              max={365}
              value={form.default_reminder_days ?? 30}
              onChange={(e) =>
                setField("default_reminder_days", Number(e.target.value) || 30)
              }
            />
          </Field>
        </CardContent>
      </Card>

      <div className="flex justify-end">
        <LoadingButton type="submit" loading={updateProfile.isPending}>
          Save Agency Profile
        </LoadingButton>
      </div>
    </form>
  )
}
