// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

let mockPathname = "/catalog/insurers"
let mockMatches: Array<{ routeId: string }> = [
  { routeId: "/_layout/catalog/insurers/" },
]

vi.mock("@tanstack/react-router", () => ({
  createFileRoute: () => (opts: { component: React.ComponentType }) => ({
    options: opts,
  }),
  Link: ({ children, to }: { children: React.ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
  Outlet: () => <div data-testid="catalog-outlet">Outlet Content</div>,
  useLocation: () => ({ pathname: mockPathname }),
  useMatches: () => mockMatches,
  useNavigate: () => vi.fn(),
}))

let pending = false

vi.mock("@/hooks/useAuth", () => ({
  default: () => ({
    isUserPending: pending,
    user: pending ? undefined : { id: "u1", role: "Admin", is_superuser: true },
  }),
}))

vi.mock("@/components/Insurers/AddInsurer", () => ({
  default: () => <button type="button">Add Insurer</button>,
}))

vi.mock("@/components/Products/AddProduct", () => ({
  AddProduct: () => <button type="button">Add Product</button>,
}))

import { Route } from "./catalog"

const CatalogLayout = Route.options.component as React.ComponentType

describe("CatalogLayout", () => {
  afterEach(() => {
    cleanup()
  })

  beforeEach(() => {
    pending = false
    mockPathname = "/catalog/insurers"
    mockMatches = [{ routeId: "/_layout/catalog/insurers/" }]
  })

  it("waits for permissions before showing or redirecting the catalog", () => {
    pending = true
    const view = render(<CatalogLayout />)
    expect(screen.getByRole("status").textContent).toContain(
      "Loading permissions",
    )
    expect(screen.queryByTestId("catalog-outlet")).toBeNull()
    pending = false
    view.rerender(<CatalogLayout />)
    expect(screen.getByTestId("catalog-outlet")).toBeTruthy()
  })

  it("renders Catalog header, tabs, and Add Insurer on /catalog/insurers", () => {
    mockPathname = "/catalog/insurers"
    mockMatches = [{ routeId: "/_layout/catalog/insurers/" }]
    render(<CatalogLayout />)

    expect(screen.getByText("Catalog")).toBeTruthy()
    expect(screen.getByRole("heading", { name: "Insurers" })).toBeTruthy()
    expect(screen.getByRole("button", { name: "Add Insurer" })).toBeTruthy()
    expect(screen.getByTestId("catalog-outlet")).toBeTruthy()
  })

  it("suppresses Catalog header, tabs, and Add button on /catalog/insurers/$insurerId", () => {
    mockPathname = "/catalog/insurers/insurer-123"
    mockMatches = [{ routeId: "/_layout/catalog/insurers/$insurerId" }]
    render(<CatalogLayout />)

    expect(screen.queryByText("Catalog")).toBeNull()
    expect(screen.queryByRole("heading", { name: "Insurers" })).toBeNull()
    expect(screen.queryByRole("button", { name: "Add Insurer" })).toBeNull()
    expect(screen.getByTestId("catalog-outlet")).toBeTruthy()
  })

  it("suppresses Catalog header, tabs, and Add button on /catalog/products/$productId", () => {
    mockPathname = "/catalog/products/product-456"
    mockMatches = [{ routeId: "/_layout/catalog/products/$productId" }]
    render(<CatalogLayout />)

    expect(screen.queryByText("Catalog")).toBeNull()
    expect(screen.queryByRole("heading", { name: "Products" })).toBeNull()
    expect(screen.queryByRole("button", { name: "Add Product" })).toBeNull()
    expect(screen.getByTestId("catalog-outlet")).toBeTruthy()
  })
})
