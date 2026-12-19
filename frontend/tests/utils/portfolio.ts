import { expect, type Page } from "@playwright/test"

// This seed has an issued motor policy and a subsequent endorsement.
export async function openMotorClient(page: Page) {
  await page.goto("/clients")
  await page
    .getByPlaceholder(/Search name, phone, PIN/)
    .filter({ visible: true })
    .fill("Agnes Njoki Mwangi")
  await page
    .getByRole("link", { name: "Agnes Njoki Mwangi", exact: true })
    .click()
  await expect(page).toHaveURL(/\/clients\/[^/]+\/policies$/)
}

export async function openMotorPolicy(page: Page) {
  await openMotorClient(page)
  await page
    .getByRole("link", { name: "Motor Private - KCM 780L", exact: true })
    .click()
  await expect(page).toHaveURL(/\/clients\/[^/]+\/policies\/[^/]+$/)
  await expect(
    page.getByRole("button", { name: "View Schedule", exact: true }),
  ).toBeEnabled()
}
