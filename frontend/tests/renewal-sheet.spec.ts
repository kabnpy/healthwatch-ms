import { expect, test } from "@playwright/test"
import { SEEDED_RENEWAL_POLICY_NUMBER } from "../scripts/seeded-fixtures.mjs"

test.describe("RenewalTransitionSheet", () => {
  test("desktop 1440x900: renders at >= 520px width with zero horizontal clipping", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto("/renewals?tab=in_workflow")
    await expect(
      page.getByRole("heading", { name: "Policy Renewals" }),
    ).toBeVisible()
    await expect(
      page.getByRole("tab", { name: /Active Workflows/ }),
    ).toHaveAttribute("aria-selected", "true")

    const row = page
      .locator("table tbody tr")
      .filter({ hasText: SEEDED_RENEWAL_POLICY_NUMBER })
    await expect(row).toBeVisible()

    const actionButton = row.getByRole("button", {
      name: "Log Insurer Terms",
      exact: true,
    })
    await expect(actionButton).toBeVisible()
    await actionButton.click()

    const dialog = page.getByRole("dialog")
    await expect(dialog).toBeVisible()

    const box = await dialog.boundingBox()
    expect(box).not.toBeNull()
    expect(box!.width).toBeGreaterThanOrEqual(520)

    const clipped = await dialog.evaluate((el) => {
      return el.scrollWidth > el.clientWidth + 1
    })
    expect(clipped).toBe(false)

    // Domain copy & jargon removal
    const text = await dialog.innerText()
    expect(text).not.toMatch(/OCC v\d+/i)
    expect(text).not.toContain("(FIXED-POINT)")
    expect(text).not.toContain("(Fixed-Point)")
    expect(text).not.toContain("DOC KEY")
    expect(text).not.toContain("Doc Key")
    expect(text).not.toContain("Carrier")
    expect(text).not.toContain("Ksh")

    await expect(dialog.getByText("Renewal Terms & Premium")).toBeVisible()
    await expect(dialog.getByText("Insurer Reference")).toBeVisible()
    await expect(dialog.getByText(/Expires:\s*\d{4}-\d{2}-\d{2}/)).toBeVisible()
  })

  test("mobile 390x844: renders at 100% width (<= 390px) with zero horizontal clipping", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto("/renewals?tab=in_workflow")
    await expect(
      page.getByRole("heading", { name: "Policy Renewals" }),
    ).toBeVisible()
    await expect(
      page.getByRole("tab", { name: /Active Workflows/ }),
    ).toHaveAttribute("aria-selected", "true")

    const mobileCard = page
      .getByTestId("renewal-mobile-card")
      .filter({ hasText: SEEDED_RENEWAL_POLICY_NUMBER })
    await expect(mobileCard).toBeVisible()

    const actionButton = mobileCard.getByRole("button", {
      name: "Log Insurer Terms",
      exact: true,
    })
    await expect(actionButton).toBeVisible()
    await actionButton.click()

    const dialog = page.getByRole("dialog")
    await expect(dialog).toBeVisible()

    const box = await dialog.boundingBox()
    expect(box).not.toBeNull()
    expect(box!.width).toBeGreaterThanOrEqual(380)
    expect(box!.width).toBeLessThanOrEqual(390)

    const clipped = await dialog.evaluate((el) => {
      return el.scrollWidth > el.clientWidth + 1
    })
    expect(clipped).toBe(false)

    // Domain copy & jargon removal
    const text = await dialog.innerText()
    expect(text).not.toMatch(/OCC v\d+/i)
    expect(text).not.toContain("(FIXED-POINT)")
    expect(text).not.toContain("(Fixed-Point)")
    expect(text).not.toContain("DOC KEY")
    expect(text).not.toContain("Doc Key")
    expect(text).not.toContain("Carrier")
    expect(text).not.toContain("Ksh")

    await expect(dialog.getByText("Renewal Terms & Premium")).toBeVisible()
    await expect(dialog.getByText("Insurer Reference")).toBeVisible()
    await expect(dialog.getByText(/Expires:\s*\d{4}-\d{2}-\d{2}/)).toBeVisible()
  })
})
