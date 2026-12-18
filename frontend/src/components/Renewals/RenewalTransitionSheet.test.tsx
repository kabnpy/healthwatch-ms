// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { RenewalTransitionSheet } from "./RenewalTransitionSheet"

const mockTransitionMutateAsync = vi.fn()
const mockUpdateMutateAsync = vi.fn()
const mockBindCalculationMutateAsync = vi.fn()
const mockUsePolicyClaimsAdvocacySummary = vi.fn()
const mockUsePolicy = vi.fn()
const mockUseRenewal = vi.fn()
const mockUseRenewals = vi.fn()

vi.mock("@/hooks/useRenewals", () => ({
  useRenewalDecisions: () => ({ data: [] }),
  useRenewalComparison: () => ({ data: undefined }),
  useRenewal: (id: string) => mockUseRenewal(id),
  useRenewals: (policyId?: string) => mockUseRenewals(policyId),
  useCreateRenewal: () => ({
    mutateAsync: vi.fn(),
    isPending: false,
  }),
  useTransitionRenewal: () => ({
    mutateAsync: mockTransitionMutateAsync,
    isPending: false,
  }),
  useUpdateRenewal: () => ({
    mutateAsync: mockUpdateMutateAsync,
    isPending: false,
  }),
  useBindRenewalCalculation: () => ({
    mutateAsync: mockBindCalculationMutateAsync,
    isPending: false,
  }),
}))

vi.mock("@/hooks/useDocuments", () => ({
  useDocuments: () => ({
    data: {
      data: [
        {
          id: "notice",
          document_type: "carrier_renewal_notice",
          file_path: "notice.pdf",
        },
      ],
    },
  }),
  useUploadDocument: () => ({ isPending: false }),
}))
vi.mock("@/components/Documents/FileViewer", () => ({ FileViewer: () => null }))

vi.mock("@/hooks/useClaims", () => ({
  usePolicyClaimsAdvocacySummary: (policyId?: string) =>
    mockUsePolicyClaimsAdvocacySummary(policyId),
}))

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: React.ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
}))

vi.mock("@/components/ui/sheet", () => ({
  Sheet: ({ open, children }: { open: boolean; children: React.ReactNode }) =>
    open ? <div>{children}</div> : null,
  SheetContent: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
  SheetHeader: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
  SheetTitle: ({ children }: { children: React.ReactNode }) => (
    <h2>{children}</h2>
  ),
  SheetDescription: ({ children }: { children: React.ReactNode }) => (
    <p>{children}</p>
  ),
  SheetFooter: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
}))

vi.mock("@/components/Insurance/AdvisoryRatingCalculator", () => ({
  AdvisoryRatingCalculator: () => null,
}))

vi.mock("@/hooks/usePolicies", () => ({
  usePolicy: (id: string) => mockUsePolicy(id),
}))

vi.mock("@/hooks/useCustomToast", () => ({
  default: () => ({
    showSuccessToast: vi.fn(),
    showErrorToast: vi.fn(),
  }),
}))

describe("RenewalTransitionSheet", () => {
  const renewal = {
    id: "ren-1",
    policy_id: "pol-1",
    client_id: "cli-1",
    status: "awaiting_carrier" as const,
    renewal_date: "2026-12-31",
    version: 3,
    proposed_premium: "180000.00",
    agreed_premium: null,
    carrier_document_key: null,
    notes: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  }

  const policy = {
    id: "pol-1",
    policy_number: "POL-TRX-09",
    client_id: "cli-1",
    status: "ACTIVE" as const,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  }

  afterEach(() => {
    cleanup()
  })

  beforeEach(() => {
    vi.clearAllMocks()
    mockTransitionMutateAsync.mockResolvedValue({})
    mockUpdateMutateAsync.mockResolvedValue({})
    mockUsePolicyClaimsAdvocacySummary.mockReturnValue({
      data: {
        policy_id: "pol-1",
        total_earned_premium: "200000.00",
        total_settled: "45000.00",
        total_open_reserves: "0.00",
        total_incurred_claims: "45000.00",
        loss_ratio_percent: "22.50",
        claims_count: 1,
        active_claims_count: 0,
        closed_or_declined_count: 0,
        advocacy_rating: "EXCELLENT",
        advocacy_note:
          "Strong candidate for renewal discount and carrier concessions.",
      },
    })
  })

  it("renders advocacy_rating, total_settled, and advocacy_note from generated summary", () => {
    mockUsePolicy.mockReturnValue({ data: policy })
    mockUseRenewal.mockReturnValue({ data: renewal })
    mockUseRenewals.mockReturnValue({ data: { data: [renewal] } })
    render(
      <RenewalTransitionSheet
        renewalId={renewal.id}
        policyId={policy.id}
        isOpen={true}
        onOpenChange={vi.fn()}
      />,
    )

    expect(screen.getByText(/EXCELLENT/i)).toBeTruthy()
    expect(screen.getAllByText(/45,000/).length).toBeGreaterThanOrEqual(1)
    expect(
      screen.getByText(
        "Strong candidate for renewal discount and carrier concessions.",
      ),
    ).toBeTruthy()
  })

  it("sends version: renewal.version on stage transitions and financial updates", async () => {
    mockUsePolicy.mockReturnValue({ data: policy })
    mockUseRenewal.mockReturnValue({ data: renewal })
    mockUseRenewals.mockReturnValue({ data: { data: [renewal] } })
    render(
      <RenewalTransitionSheet
        renewalId={renewal.id}
        policyId={policy.id}
        isOpen={true}
        onOpenChange={vi.fn()}
      />,
    )

    const saveBtn = screen.getByRole("button", {
      name: /save schedule changes/i,
    })
    fireEvent.click(saveBtn)

    expect(mockUpdateMutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({
        id: "ren-1",
        data: expect.objectContaining({
          expected_version: 3,
        }),
      }),
    )

    const transitionBtn = screen.getByRole("button", {
      name: /mark insurer terms received/i,
    })
    fireEvent.click(transitionBtn)

    expect(mockTransitionMutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({
        id: "ren-1",
        data: expect.objectContaining({
          expected_version: 3,
        }),
      }),
    )
  })

  it("requires the agent to confirm the selected notice before recording an invitation", () => {
    mockUsePolicy.mockReturnValue({ data: policy })
    mockUseRenewal.mockReturnValue({
      data: { ...renewal, status: "carrier_received" },
    })
    render(
      <RenewalTransitionSheet
        renewalId={renewal.id}
        policyId={policy.id}
        isOpen={true}
        onOpenChange={vi.fn()}
      />,
    )
    const invite = screen.getByRole("button", {
      name: /record reviewed invitation/i,
    })
    fireEvent.change(screen.getByLabelText("Evidence on file"), {
      target: { value: "notice" },
    })
    fireEvent.click(invite)
    expect(mockTransitionMutateAsync).not.toHaveBeenCalled()
    fireEvent.click(screen.getByLabelText(/I compared the insurer terms/))
    fireEvent.click(invite)
    expect(mockTransitionMutateAsync).toHaveBeenCalledWith({
      id: "ren-1",
      data: expect.objectContaining({
        confirmed: true,
        document_id: "notice",
        target_status: "client_invited",
        proposed_premium: "180000",
      }),
    })
  })

  it("renders Cancel Renewal button for in-flight renewals and transitions to cancelled", async () => {
    mockUsePolicy.mockReturnValue({ data: policy })
    mockUseRenewal.mockReturnValue({ data: renewal })
    mockUseRenewals.mockReturnValue({ data: { data: [renewal] } })
    render(
      <RenewalTransitionSheet
        renewalId={renewal.id}
        policyId={policy.id}
        isOpen={true}
        onOpenChange={vi.fn()}
      />,
    )

    const cancelBtn = screen.getByRole("button", { name: /cancel renewal/i })
    fireEvent.click(cancelBtn)

    expect(mockTransitionMutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({
        id: "ren-1",
        data: expect.objectContaining({
          target_status: "cancelled",
          expected_version: 3,
        }),
      }),
    )
  })
})
