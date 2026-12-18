import { expect, test } from "@playwright/test"
import { openMotorPolicy } from "./utils/portfolio"

test.describe("Issued motor policy documents", () => {
  test.beforeEach(async ({ page }) => {
    await openMotorPolicy(page)
  })
  test("Schedule shows the configured agency, insured, product and cover period", async ({
    page,
  }) => {
    await page
      .getByRole("button", { name: "View Schedule", exact: true })
      .click()
    const schedule = page
      .getByRole("dialog")
      .frameLocator('iframe[title="Canonical Document Schedule"]')
    await expect(
      schedule.getByRole("heading", { name: "Policy Schedule & Risk Note" }),
    ).toBeVisible()
    await expect(schedule.locator(".brand-title")).toHaveText(
      "Insurance Agency",
    )
    await expect(
      schedule.getByText("Insured Client", { exact: true }),
    ).toBeVisible()
    await expect(
      schedule.getByText("Agnes Njoki Mwangi", { exact: true }),
    ).toBeVisible()
    await expect(schedule.getByText("Product", { exact: true })).toBeVisible()
    await expect(
      schedule.getByText("Cover Period:", { exact: true }),
    ).toBeVisible()
  })
  test("History opens the risk note in the document viewer", async ({
    page,
  }) => {
    await page.getByRole("tab", { name: "Risk Note Versions" }).click()
    await page
      .getByRole("button", { name: "View", exact: true })
      .first()
      .click()
    const dialog = page.getByRole("dialog")
    await expect(dialog).toBeVisible()
    await expect(
      dialog
        .frameLocator('iframe[title="Canonical Document Schedule"]')
        .getByRole("heading", { name: "Policy Schedule & Risk Note" }),
    ).toBeVisible()
  })
})
