// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import type React from "react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { SidebarProvider } from "@/components/ui/sidebar"
import { AppSidebar } from "./AppSidebar"

afterEach(() => {
  cleanup()
})

vi.mock("@tanstack/react-router", () => ({
  Link: ({
    children,
    to,
    ...props
  }: {
    children: React.ReactNode
    to: string
  }) => (
    <a href={to} {...props}>
      {children}
    </a>
  ),
  useRouterState: () => ({ location: { pathname: "/" } }),
}))

const mockUserState = {
  user: {
    id: "u-1",
    email: "agent@agency.co.ke",
    full_name: "Agent One",
    role: "Agent",
    is_superuser: false,
  },
  logout: vi.fn(),
}

vi.mock("@/hooks/useAuth", () => ({
  default: () => mockUserState,
}))

vi.mock("@/components/theme-provider", () => ({
  useTheme: () => ({
    theme: "system",
    setTheme: vi.fn(),
  }),
}))

vi.mock("@/hooks/use-mobile", () => ({
  useIsMobile: () => false,
}))

describe("AppSidebar", () => {
  it("opens the account menu and signs out", async () => {
    render(
      <SidebarProvider>
        <AppSidebar />
      </SidebarProvider>,
    )
    fireEvent.keyDown(screen.getByTestId("user-menu"), { key: "ArrowDown" })
    fireEvent.click(await screen.findByRole("menuitem", { name: /log out/i }))
    expect(mockUserState.logout).toHaveBeenCalledOnce()
  })
  it("renders inset variant, compact header, and omits AgencyStatusBadge", () => {
    const { container } = render(
      <SidebarProvider>
        <AppSidebar />
      </SidebarProvider>,
    )

    const insetSidebar = container.querySelector('[data-variant="inset"]')
    expect(insetSidebar).not.toBeNull()

    const header = container.querySelector('[data-sidebar="header"]')
    expect(header?.className).toContain("py-2")
    expect(header?.className).toContain("pb-3")
    expect(header?.className).not.toContain("py-6")

    const content = container.querySelector('[data-sidebar="content"]')
    expect(content?.className).toContain("pt-2")

    expect(screen.queryByText(/Operational/i)).toBeNull()
  })

  it("wraps SidebarAppearance inside SidebarMenu so no list bullet appears", () => {
    const { container } = render(
      <SidebarProvider>
        <AppSidebar />
      </SidebarProvider>,
    )

    const themeButton = container.querySelector('[data-testid="theme-button"]')
    expect(themeButton).not.toBeNull()
    const menuItem = themeButton?.closest('[data-sidebar="menu-item"]')
    expect(menuItem?.parentElement?.tagName).toBe("UL")
    expect(menuItem?.parentElement?.getAttribute("data-sidebar")).toBe("menu")
    expect(menuItem?.parentElement?.className).toContain("gap-1")

    const navButton = container.querySelector('[data-sidebar="menu-button"]')
    expect(navButton?.className.split(/\s+/)).not.toContain("font-medium")
  })

  it("shows Admin and Catalog links for Admin role even when is_superuser is false", () => {
    mockUserState.user = {
      id: "u-admin",
      email: "admin@agency.co.ke",
      full_name: "Agency Admin",
      role: "Admin",
      is_superuser: false,
    }
    render(
      <SidebarProvider>
        <AppSidebar />
      </SidebarProvider>,
    )

    expect(screen.getByText("Admin")).toBeTruthy()
    expect(screen.getByText("Catalog")).toBeTruthy()
  })
})
