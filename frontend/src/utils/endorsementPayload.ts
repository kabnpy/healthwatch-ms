import type { EndorsementCreate } from "@/client"

export interface EndorsementFormValues {
  effective_date?: string | null
  change_description: string
  cover_snapshot: Record<string, unknown>
}

export function buildEndorsementPayload(
  values: EndorsementFormValues,
): EndorsementCreate {
  const sanitizedDetails: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(values.cover_snapshot)) {
    if (typeof value === "number" && Number.isNaN(value)) {
      continue
    }
    if (value !== undefined) {
      sanitizedDetails[key] = value
    }
  }

  const trimmedDate = values.effective_date?.trim()

  return {
    effective_date: trimmedDate ? trimmedDate : null,
    change_description: values.change_description.trim(),
    cover_snapshot: sanitizedDetails,
  }
}
