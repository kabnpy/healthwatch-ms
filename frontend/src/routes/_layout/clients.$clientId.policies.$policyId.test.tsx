// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { Route } from "./clients.$clientId.policies.$policyId"

let mockRenewalsData: { data: Array<Record<string, unknown>> } = { data: [] }

vi.mock("@tanstack/react-router", () => ({
  createFileRoute: () => (opts: { component: React.ComponentType }) => ({
    options: opts,
    useParams: () => ({ clientId: "cli-1", policyId: "pol-1" }),
  }),
  Link: ({ children, to }: { children: React.ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
}))

vi.mock("@/hooks/usePolicies", () => ({
  usePolicyDashboard: () => ({
    policy: {
      id: "pol-1",
      policy_number: "POL-2026-001",
      client_id: "cli-1",
      status: "Active",
      product: {
        id: "prod-1",
        name: "Motor Private",
        class_of_insurance: "Motor Private",
      },
    },
    latestRiskNote: {
      id: "rn-1",
      coverage_start: "2026-01-01",
      coverage_end: "2026-12-31",
      cover_snapshot: {},
    },
    riskNotes: [],
    isLoading: false,
  }),
}))

vi.mock("@/hooks/useClients", () => ({
  useClient: () => ({
    data: { id: "cli-1", name: "Acme Corp" },
  }),
}))

vi.mock("@/hooks/useRenewals", () => ({
  useRenewals: () => ({
    data: mockRenewalsData,
  }),
}))

vi.mock("@/components/Insurance/PolicyHeader", () => ({
  PolicyHeader: ({
    onRenew,
    onEndorse,
  }: {
    onRenew: () => void
    onEndorse: () => void
  }) => (
    <div>
      <button type="button" onClick={onRenew}>
        Renew
      </button>
      <button type="button" onClick={onEndorse}>
        Endorse
      </button>
    </div>
  ),
}))

vi.mock("@/components/Insurance/EndorsementForm", () => ({
  EndorsementForm: () => <div data-testid="endorsement-form" />,
}))

vi.mock("@/components/Renewals/RenewalTransitionSheet", () => ({
  RenewalTransitionSheet: ({
    isOpen,
    renewal,
  }: {
    isOpen: boolean
    renewal?: { id: string } | null
  }) =>
    isOpen ? (
      <div data-testid="renewal-transition-sheet">
        {renewal ? renewal.id : "new-renewal"}
      </div>
    ) : null,
}))

vi.mock("@/components/Documents/DocumentPreviewDrawer", () => ({
  DocumentPreviewDrawer: () => null,
}))

vi.mock("@/components/Insurance/PolicyOverviewTab", () => ({
  PolicyOverviewTab: () => null,
}))
vi.mock("@/components/Insurance/PolicyHistoryTab", () => ({
  PolicyHistoryTab: () => null,
}))
vi.mock("@/components/Insurance/PolicyDocumentsTab", () => ({
  PolicyDocumentsTab: () => null,
}))
vi.mock("@/components/Insurance/PolicyTimelineTab", () => ({
  PolicyTimelineTab: () => null,
}))

describe("PolicyDetailPage renewal wiring", () => {
  afterEach(() => {
    cleanup()
  })

  beforeEach(() => {
    mockRenewalsData = { data: [] }
  })

  it("opens RenewalTransitionSheet (never EndorsementForm) when Renew is clicked", () => {
    const Component = Route.options.component!
    render(<Component />)

    fireEvent.click(screen.getByRole("button", { name: /^Renew$/i }))

    expect(screen.getByTestId("renewal-transition-sheet")).toBeDefined()
    expect(screen.queryByTestId("endorsement-form")).toBeNull()
  })

  it("renders an in-flight renewal status banner when an active renewal exists", () => {
    mockRenewalsData = {
      data: [
        {
          id: "ren-active-1",
          policy_id: "pol-1",
          status: "awaiting_carrier",
          renewal_date: "2026-12-31",
          version: 1,
        },
      ],
    }

    const Component = Route.options.component!
    render(<Component />)

    const banner = screen.getByTestId("active-renewal-banner")
    expect(banner.textContent).toContain("Renewal in progress")
  })
})
