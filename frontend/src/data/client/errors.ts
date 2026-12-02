export type NormalizedApiErrorCode =
  | "CONFLICT"
  | "VALIDATION_ERROR"
  | "NOT_FOUND"
  | "UNAUTHORIZED"
  | "FORBIDDEN"
  | "SERVER_ERROR"
  | "UNKNOWN"

export interface NormalizedApiError {
  status: number
  code: NormalizedApiErrorCode
  message: string
  isConflict: boolean
  isValidation: boolean
  fieldErrors?: Record<string, string[]>
  detail?: unknown
}

interface ValidationDetailItem {
  loc?: Array<string | number>
  msg?: string
}

const STATUS_CODE_MAP: Record<number, NormalizedApiErrorCode> = {
  401: "UNAUTHORIZED",
  403: "FORBIDDEN",
  404: "NOT_FOUND",
  409: "CONFLICT",
  422: "VALIDATION_ERROR",
}

function extractStatusAndDetail(error: unknown): {
  status: number
  detail: unknown
} {
  if (typeof error === "object" && error !== null) {
    const record = error as Record<string, unknown>
    const response = record.response as Record<string, unknown> | undefined
    const status =
      typeof response?.status === "number"
        ? response.status
        : typeof record.status === "number"
          ? record.status
          : 0
    const data = response?.data as Record<string, unknown> | undefined
    const detail = data?.detail ?? record.detail
    return { status, detail }
  }
  return { status: 0, detail: undefined }
}

function parseValidationDetails(detail: unknown): {
  message: string
  fieldErrors: Record<string, string[]>
} | null {
  if (!Array.isArray(detail)) {
    return null
  }
  const fieldErrors: Record<string, string[]> = {}
  const parts: string[] = []

  for (const item of detail as ValidationDetailItem[]) {
    const msg = typeof item?.msg === "string" ? item.msg : "Invalid value"
    const loc = Array.isArray(item?.loc) ? item.loc : []
    const field =
      loc.length > 0 ? String(loc[loc.length - 1]) : "non_field_error"
    if (!fieldErrors[field]) {
      fieldErrors[field] = []
    }
    fieldErrors[field].push(msg)
    parts.push(`${field}: ${msg}`)
  }

  return {
    message: parts.length > 0 ? parts.join("; ") : "Validation error",
    fieldErrors,
  }
}

/**
 * Normalize Axios/FastAPI/in-memory errors into a single predictable shape.
 * Handles HTTP 409 OCC conflicts and FastAPI 422 validation detail payloads.
 */
export function parseApiError(error: unknown): NormalizedApiError {
  const { status, detail } = extractStatusAndDetail(error)
  const code: NormalizedApiErrorCode =
    STATUS_CODE_MAP[status] ?? (status >= 500 ? "SERVER_ERROR" : "UNKNOWN")

  if (status === 422) {
    const validation = parseValidationDetails(detail)
    if (validation) {
      return {
        status,
        code: "VALIDATION_ERROR",
        message: validation.message,
        isConflict: false,
        isValidation: true,
        fieldErrors: validation.fieldErrors,
        detail,
      }
    }
  }

  const message =
    typeof detail === "string" && detail.length > 0
      ? detail
      : error instanceof Error && error.message.length > 0
        ? error.message
        : "An unexpected error occurred"

  return {
    status,
    code,
    message,
    isConflict: status === 409,
    isValidation: status === 422,
    ...(detail !== undefined ? { detail } : {}),
  }
}
