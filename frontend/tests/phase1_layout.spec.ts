import { expect, test } from "@playwright/test"
import { openMotorPolicy } from "./utils/portfolio"

test.describe("Phase 1: Identity & Layout Foundation", () => {
  test.beforeEach(async ({ page }) => {
    test.setTimeout(60000)
    await page.goto("/")
  })

  test("Sidebar is present and has correct items", async ({ page }) => {
    const sidebar = page.locator('[data-sidebar="sidebar"]')
    await expect(sidebar).toBeVisible()
    await expect(sidebar.getByText("Dashboard")).toBeVisible()
    await expect(sidebar.getByText("Clients")).toBeVisible()
    await expect(sidebar.getByText("Quotations")).toBeVisible()
    await expect(sidebar.getByText("Renewals")).toBeVisible()
  })

  test("Breadcrumbs are present in the header", async ({ page }) => {
    const header = page.locator("header")
    await expect(header).toBeVisible()
    const breadcrumbs = header.locator("nav").filter({ hasText: "Home" })
    await expect(breadcrumbs).toBeVisible()
  })

  test("Layered navigation works (Home -> Clients)", async ({ page }) => {
    await page.goto("/clients")
    await expect(
      page.getByRole("heading", { name: "Clients", exact: true }),
    ).toBeVisible()

    const breadcrumbs = page.locator("header nav")
    await expect(breadcrumbs.getByText("Home")).toBeVisible()
    await expect(breadcrumbs.getByText("Clients")).toBeVisible()
  })

  test("Client page has correct breadcrumbs", async ({ page }) => {
    await page.goto("/clients")

    // Wait for table to load
    await page.waitForSelector("table")

    // Click on the first client in the table
    // The name is a link that goes to /policies
    const firstClientLink = page
      .locator("table tbody tr")
      .first()
      .getByRole("link")
      .first()
    const rawClientName = await firstClientLink.textContent()
    expect(rawClientName).not.toBeNull()
    if (rawClientName === null) {
      throw new Error("Expected first client link to contain text")
    }
    const clientName = rawClientName.trim()
    expect(clientName.length).toBeGreaterThan(0)
    await firstClientLink.click()

    // Verify breadcrumbs: Home / Clients / [Client Name]
    const breadcrumbs = page.locator("header nav")
    await expect(breadcrumbs.getByText("Home")).toBeVisible()
    await expect(breadcrumbs.getByText("Clients")).toBeVisible()

    // The client name should be in the breadcrumbs
    await expect(breadcrumbs.getByText(clientName)).toBeVisible()
  })

  test("Policy page has correct layout and header", async ({ page }) => {
    await openMotorPolicy(page)
    // Verify PolicyHeader
    await expect(
      page.getByRole("button", { name: "Renew", exact: true }),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Endorse", exact: true }),
    ).toBeVisible()

    // Verify Breadcrumbs: Home / [Policy]
    const breadcrumbs = page.locator("header nav")
    await expect(breadcrumbs.getByText("Home")).toBeVisible()
  })
})
