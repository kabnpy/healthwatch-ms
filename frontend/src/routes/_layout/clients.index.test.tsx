// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"
import {
  clientDataQueries,
  createClientDataQueries,
  createInMemoryClientTransport,
} from "@/data/client"
import { Route } from "./clients.index"

vi.mock("@tanstack/react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@tanstack/react-router")>()
  return {
    ...actual,
    Link: ({ children, to }: { children: React.ReactNode; to?: string }) => (
      <a href={to ?? "#"}>{children}</a>
    ),
  }
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe("Clients directory", () => {
  it("renders active_policy_count from ClientPublic via QueryClient", async () => {
    const transport = createInMemoryClientTransport({
      clients: [
        {
          id: "client-1",
          name: "Acme Logistics",
          client_type: "Corporate",
          email: "ops@acme.co.ke",
          phone: "+254700000001",
        },
      ],
      policies: [
        {
          id: "pol-1",
          policy_number: "POL-001",
          client_id: "client-1",
          product_id: "prod-1",
          status: "Active",
          total_premium: "10000.00",
        },
        {
          id: "pol-2",
          policy_number: "POL-002",
          client_id: "client-1",
          product_id: "prod-1",
          status: "Active",
          total_premium: "20000.00",
        },
        {
          id: "pol-3",
          policy_number: "POL-003",
          client_id: "client-1",
          product_id: "prod-1",
          status: "Active",
          total_premium: "30000.00",
        },
      ],
    })
    const inMemoryQueries = createClientDataQueries(transport)
    const listSpy = vi
      .spyOn(clientDataQueries.clients, "list")
      .mockImplementation((params) => inMemoryQueries.clients.list(params))

    const Component = Route.options.component!
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })

    render(
      <QueryClientProvider client={qc}>
        <Component />
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getAllByText("Acme Logistics").length).toBeGreaterThan(0)
    })
    expect(screen.getAllByText(/\b3\b/).length).toBeGreaterThan(0)
    expect(listSpy).toHaveBeenCalled()
  })

  it("renders QueryErrorBanner on query failure and retries on click", async () => {
    let shouldFail = true
    const transport = createInMemoryClientTransport({
      clients: [
        {
          id: "client-1",
          name: "Recovered Client",
          client_type: "Individual",
          active_policy_count: 1,
        },
      ],
    })
    const inMemoryQueries = createClientDataQueries(transport)
    const baseQuery = inMemoryQueries.clients.list({ skip: 0, limit: 100 })

    vi.spyOn(clientDataQueries.clients, "list").mockReturnValue({
      ...baseQuery,
      queryFn: async () => {
        if (shouldFail) {
          throw new Error("Network error")
        }
        return transport.clients.list({ skip: 0, limit: 100 })
      },
    })

    const Component = Route.options.component!
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })

    render(
      <QueryClientProvider client={qc}>
        <Component />
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toContain(
        "Failed to load clients",
      )
    })

    shouldFail = false
    fireEvent.click(screen.getByRole("button", { name: /retry/i }))

    await waitFor(() => {
      expect(screen.getAllByText("Recovered Client").length).toBeGreaterThan(0)
    })
  })
})
