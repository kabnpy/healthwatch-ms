import { useState } from "react"
import type { DocumentType, RenewalPublic } from "@/client"
import { FileViewer } from "@/components/Documents/FileViewer"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { useDocuments, useUploadDocument } from "@/hooks/useDocuments"
import { useRenewalDecisions } from "@/hooks/useRenewals"
import { formatCurrency } from "@/utils"

export interface EvidenceInput {
  document_id?: string
  confirmed?: boolean
  decision_note?: string
}

const steps = {
  carrier_received: {
    types: ["carrier_renewal_notice", "other"],
    check:
      "I compared the insurer terms with the expiring cover and resolved discrepancies.",
    note: "For exceptions or changes, record the reason, insurer contact, date, channel and terms.",
  },
  client_invited: {
    types: ["insurer_receipt"],
    check:
      "I verified full settlement for this renewal and the client's instructions.",
    note: "Record the client’s instructions and verified receipt reference.",
  },
  paid: {
    types: ["policy_schedule", "cover_note"],
    check: "The insurer confirmed cover for this exact period and these terms.",
    note: "Record any additional confirmation details.",
  },
} as const

export function RenewalEvidence({
  renewal,
  value,
  onChange,
}: {
  renewal: RenewalPublic
  value: EvidenceInput
  onChange: (input: EvidenceInput) => void
}) {
  const stage =
    renewal.status === "changes_requested" ? "carrier_received" : renewal.status
  const step =
    stage && stage in steps ? steps[stage as keyof typeof steps] : undefined
  const { data: history } = useRenewalDecisions(renewal.id)
  const { data: files } = useDocuments(renewal.id, "Renewal")
  const upload = useUploadDocument()
  const [alternate, setAlternate] = useState(false)
  const [preview, setPreview] = useState("")
  const type: DocumentType | undefined = step?.types[alternate ? 1 : 0]
  const choose = (id: string) => {
    onChange({ ...value, document_id: id, confirmed: false })
    setPreview(id)
  }
  return (
    <section className="space-y-3 rounded-lg border p-4 text-sm">
      <h3 className="font-semibold">Renewal evidence</h3>
      <p>
        {renewal.renewal_period_start} – {renewal.renewal_period_end}
      </p>
      {!!history?.length && (
        <details>
          <summary className="cursor-pointer text-xs">
            Decision history ({history.length})
          </summary>
          {history.map((event) => (
            <div key={event.version} className="mt-2 border-t pt-2 text-xs">
              <p>
                {event.stage.replace(/_/g, " ")} ·{" "}
                {event.recorded_at &&
                  new Date(event.recorded_at).toLocaleString()}
              </p>
              {event.details.agreed_premium != null && (
                <p className="font-mono tabular-nums text-right">
                  Proposed{" "}
                  {formatCurrency(String(event.details.proposed_premium))} ·
                  Agreed {formatCurrency(String(event.details.agreed_premium))}
                </p>
              )}
              <p className="break-words">{String(event.details.note ?? "")}</p>
              {event.document_id && (
                <button
                  type="button"
                  className="underline"
                  onClick={() => setPreview(event.document_id ?? "")}
                >
                  View evidence
                </button>
              )}
            </div>
          ))}
        </details>
      )}
      {stage === "client_invited" && (
        <p>
          Ask finance to verify the uploaded insurer receipt in Direct
          Settlements before recording payment.
        </p>
      )}
      {stage === "client_invited" && (
        <label htmlFor="early-schedule">
          Schedule received early
          <Input
            id="early-schedule"
            type="file"
            disabled={upload.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file)
                upload.mutate({
                  file,
                  entity_type: "Renewal",
                  entity_id: renewal.id,
                  document_type: "policy_schedule",
                  metadata: { filename: file.name },
                })
              e.target.value = ""
            }}
          />
        </label>
      )}
      {step && type && (
        <>
          {step.types.length > 1 && (
            <label className="flex items-center gap-2 text-xs">
              <input
                type="checkbox"
                checked={alternate}
                onChange={(e) => {
                  setAlternate(e.target.checked)
                  choose("")
                }}
              />
              {stage === "paid"
                ? "Use insurer cover note"
                : "Use alternative written insurer evidence"}
            </label>
          )}
          <label htmlFor="renewal-file" className="block text-xs">
            Attach{" "}
            {type === "other"
              ? "insurer correspondence"
              : type.replace(/_/g, " ")}
            <Input
              className="mt-1"
              id="renewal-file"
              type="file"
              disabled={upload.isPending}
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (!file) return
                e.target.value = ""
                choose("")
                upload.mutate(
                  {
                    file,
                    entity_type: "Renewal",
                    entity_id: renewal.id,
                    document_type: type,
                    metadata: { filename: file.name },
                  },
                  { onSuccess: (doc) => choose(doc.id) },
                )
              }}
            />
          </label>
          <select
            aria-label="Evidence on file"
            className="w-full rounded border bg-background p-2 text-xs"
            value={value.document_id ?? ""}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="">Select evidence on file</option>
            {files?.data
              .filter((doc) => doc.document_type === type)
              .map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {String(
                    doc.doc_metadata?.filename ??
                      doc.file_path.split("/").pop(),
                  )}
                </option>
              ))}
          </select>
          <Textarea
            aria-label="Decision details"
            placeholder={step.note}
            value={value.decision_note ?? ""}
            onChange={(e) =>
              onChange({
                ...value,
                decision_note: e.target.value,
                confirmed: false,
              })
            }
          />
          <label className="flex items-start gap-2 text-xs">
            <input
              type="checkbox"
              disabled={!value.document_id}
              checked={value.confirmed ?? false}
              onChange={(e) =>
                onChange({ ...value, confirmed: e.target.checked })
              }
            />
            {step.check}
          </label>
        </>
      )}
      {preview && (
        <div className="h-80">
          <FileViewer id={preview} onClose={() => setPreview("")} />
        </div>
      )}
    </section>
  )
}
