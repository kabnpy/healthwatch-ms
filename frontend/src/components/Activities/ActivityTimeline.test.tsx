// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { ActivityTimeline } from "./ActivityTimeline"

vi.mock("@/hooks/usePolicies", () => ({
  useActivities: () => ({
    data: {
      data: [
        {
          id: "act-1",
          client_id: "client-1",
          activity_type: "note",
          body: "Called client about renewal",
          created_at: "2026-01-15T10:00:00Z",
          created_by_id: "user-uuid-1234-5678",
        },
      ],
      count: 1,
    },
    isLoading: false,
  }),
  useCreateActivity: () => ({
    mutateAsync: vi.fn(),
    isPending: false,
  }),
}))

vi.mock("@/hooks/useCustomToast", () => ({
  default: () => ({
    showSuccessToast: vi.fn(),
    showErrorToast: vi.fn(),
  }),
}))

vi.mock("@tanstack/react-query", async () => {
  const actual = await vi.importActual<typeof import("@tanstack/react-query")>(
    "@tanstack/react-query",
  )
  return {
    ...actual,
    useQuery: () => ({
      data: {
        data: [
          {
            id: "user-uuid-1234-5678",
            email: "jane@healthwatch.co.ke",
            full_name: "Jane Wanjiku",
          },
        ],
      },
    }),
  }
})

describe("ActivityTimeline", () => {
  beforeEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it("displays resolved staff author name instead of raw UUID prefix", () => {
    render(<ActivityTimeline clientId="client-1" />)

    expect(screen.getByText("Jane Wanjiku")).toBeTruthy()
    expect(screen.queryByText(/Staff \(user-uui\)/)).toBeNull()
  })
})
