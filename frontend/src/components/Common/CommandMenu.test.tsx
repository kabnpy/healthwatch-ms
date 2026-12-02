// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest"
import { CommandMenu } from "./CommandMenu"

afterEach(() => {
  cleanup()
})

beforeAll(() => {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  }
  Element.prototype.scrollIntoView = vi.fn()
})

const mockNavigate = vi.fn()

vi.mock("@tanstack/react-router", () => ({
  useNavigate: () => mockNavigate,
}))

const useCommandMenuDataMock = vi.fn((_open: boolean) => ({
  clients: [],
  policies: [],
  invoices: [],
  payments: [],
  expiringPolicies: [],
}))

vi.mock("@/hooks/useCommandMenuData", () => ({
  useCommandMenuData: (open: boolean) => useCommandMenuDataMock(open),
}))

vi.mock("@/components/ui/command", () => ({
  CommandDialog: ({ open, children, className }: any) =>
    open ? (
      <div data-slot="dialog-content" className={className ?? "sm:max-w-xl"}>
        {children}
      </div>
    ) : null,
  CommandInput: ({ placeholder }: any) => <input placeholder={placeholder} />,
  CommandList: ({ children }: any) => <div>{children}</div>,
  CommandEmpty: ({ children }: any) => <div>{children}</div>,
  CommandGroup: ({ heading, children }: any) => (
    <div>
      <div>{heading}</div>
      {children}
    </div>
  ),
  CommandItem: ({ children, onSelect }: any) => (
    <button type="button" onClick={onSelect}>
      {children}
    </button>
  ),
  CommandSeparator: () => <hr />,
  CommandShortcut: ({ children }: any) => <span>{children}</span>,
}))

vi.mock("@/components/Insurance/AdvisoryRatingCalculator", () => ({
  AdvisoryRatingCalculator: ({ isOpen }: { isOpen: boolean }) =>
    isOpen ? <div data-testid="advisory-rating-calculator" /> : null,
}))

describe("CommandMenu", () => {
  it("opens global command palette dialog when search trigger button is clicked", () => {
    render(<CommandMenu />)

    const trigger = screen.getByRole("button", {
      name: /search clients, policies, renewals/i,
    })
    expect(trigger.className).toContain("h-8")

    fireEvent.click(trigger)

    const input = screen.getByPlaceholderText(
      "Type a command or search clients, policies, renewals...",
    )
    expect(input).toBeTruthy()
    const dialog = input.closest('[data-slot="dialog-content"]')
    expect(dialog?.className).toContain("sm:max-w-xl")
  })

  it("navigates to /clients/$clientId/policies when selecting a client and labels User Settings", () => {
    mockNavigate.mockReset()
    useCommandMenuDataMock.mockReturnValue({
      clients: [
        {
          id: "client-42",
          name: "Amina Wanjiku",
          kra_pin: "A001234567B",
          phone: "+254700000000",
          email: "amina@example.com",
        } as never,
      ],
      policies: [],
      invoices: [],
      payments: [],
      expiringPolicies: [],
    })

    render(<CommandMenu />)
    fireEvent.click(
      screen.getByRole("button", {
        name: /search clients, policies, renewals/i,
      }),
    )

    expect(screen.getByText("User Settings")).toBeTruthy()
    expect(screen.queryByText("System Settings")).toBeNull()

    fireEvent.click(screen.getByText("Amina Wanjiku"))
    expect(mockNavigate).toHaveBeenCalledWith({
      to: "/clients/$clientId/policies",
      params: { clientId: "client-42" },
    })
  })

  it("opens Advisory Rating Calculator when Alt+Q (⌥Q) is pressed", () => {
    render(<CommandMenu />)
    expect(screen.queryByTestId("advisory-rating-calculator")).toBeNull()

    fireEvent.keyDown(document, { key: "q", code: "KeyQ", altKey: true })
    expect(screen.getByTestId("advisory-rating-calculator")).toBeTruthy()
  })
})
