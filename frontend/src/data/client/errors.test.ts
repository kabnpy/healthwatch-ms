import { describe, expect, it } from "vitest"
import { parseApiError } from "./errors"

describe("parseApiError", () => {
  it("normalizes HTTP 409 OCC conflict errors", () => {
    const axiosLikeError = {
      response: {
        status: 409,
        data: {
          detail: "Optimistic concurrency conflict: policy version mismatch",
        },
      },
    }

    const parsed = parseApiError(axiosLikeError)
    expect(parsed).toEqual({
      status: 409,
      code: "CONFLICT",
      message: "Optimistic concurrency conflict: policy version mismatch",
      isConflict: true,
      isValidation: false,
      detail: "Optimistic concurrency conflict: policy version mismatch",
    })
  })

  it("normalizes FastAPI 422 validation detail arrays into fieldErrors", () => {
    const validationError = {
      response: {
        status: 422,
        data: {
          detail: [
            {
              loc: ["body", "kra_pin"],
              msg: "String should have at least 5 characters",
              type: "string_too_short",
            },
            {
              loc: ["body", "email"],
              msg: "value is not a valid email address",
              type: "value_error",
            },
          ],
        },
      },
    }

    const parsed = parseApiError(validationError)
    expect(parsed.status).toBe(422)
    expect(parsed.code).toBe("VALIDATION_ERROR")
    expect(parsed.isValidation).toBe(true)
    expect(parsed.isConflict).toBe(false)
    expect(parsed.fieldErrors).toEqual({
      kra_pin: ["String should have at least 5 characters"],
      email: ["value is not a valid email address"],
    })
    expect(parsed.message).toContain("kra_pin")
    expect(parsed.message).toContain("email")
  })

  it("normalizes plain Error instances and unknown values", () => {
    const err = parseApiError(new Error("Network timeout"))
    expect(err.code).toBe("UNKNOWN")
    expect(err.message).toBe("Network timeout")
    expect(err.isConflict).toBe(false)
    expect(err.isValidation).toBe(false)

    const unknownErr = parseApiError("unexpected")
    expect(unknownErr.code).toBe("UNKNOWN")
    expect(unknownErr.message).toBe("An unexpected error occurred")
  })
})
