import { test } from "@playwright/test"
import { setupRouteAuditor } from "./utils/routeAuditor"

test.describe("Smoke: Application Navigation & Route Health", () => {
  test.beforeEach(async ({ page }) => {
    test.setTimeout(60000)
    await page.goto("/")
  })

  const routes = [
    {
      name: "Dashboard",
      path: "/",
      heading: /Agency Command Deck|Dashboard|HealthWatch/i,
    },
    { name: "Clients Hub", path: "/clients", heading: /Clients/i },
    {
      name: "Legacy policies redirect",
      path: "/policies",
      heading: /^Clients$/i,
    },
    {
      name: "Renewals",
      path: "/renewals",
      heading: /Renewals Desk|Policy Renewals|Renewals/i,
    },
    {
      name: "Financials Ledger",
      path: "/financials",
      heading: /Finances & Invoicing/i,
    },
    {
      name: "Catalog Products",
      path: "/catalog/products",
      heading: /Catalog|Products/i,
    },
    {
      name: "Catalog Insurers",
      path: "/catalog/insurers",
      heading: /Insurance Carriers|Insurers|Catalog/i,
    },
    {
      name: "Admin Users",
      path: "/admin",
      heading: /Agency & Staff Administration/i,
    },
    { name: "User Settings", path: "/settings", heading: /User Settings/i },
  ]

  for (const r of routes) {
    test(`Navigate to ${r.name} (${r.path}) without errors`, async ({
      page,
    }) => {
      const auditor = setupRouteAuditor(page)

      await page.goto(r.path)
      await page.waitForLoadState("networkidle")

      if (r.path === "/policies") await page.waitForURL(/\/clients$/)
      await auditor.assertCleanNavigation(r.heading)
    })
  }

  test("Sidebar clicks navigate cleanly across top-level views", async ({
    page,
  }) => {
    const auditor = setupRouteAuditor(page)

    // Clients
    await page.getByRole("link", { name: "Clients" }).first().click()
    await page.waitForURL(/\/clients/)
    await auditor.assertCleanNavigation(/Clients/i)

    await page
      .getByRole("link", { name: "Agnes Njoki Mwangi", exact: true })
      .click()
    await page.waitForURL(/\/clients\/[^/]+\/policies$/)
    await auditor.assertCleanNavigation(/Active Policies & Covers/i)

    await page.getByRole("link", { name: "Quotations", exact: true }).click()
    await page.waitForURL(/\/quotations/)
    await auditor.assertCleanNavigation(/Quotations & Placements/i)

    // Renewals
    await page.getByRole("link", { name: "Renewals" }).first().click()
    await page.waitForURL(/\/renewals/)
    await auditor.assertCleanNavigation(
      /Renewals Desk|Policy Renewals|Renewals/i,
    )

    // Financials
    await page.getByRole("link", { name: "Financials" }).first().click()
    await page.waitForURL(/\/financials/)
    await auditor.assertCleanNavigation(/Finances & Invoicing/i)
  })
})
