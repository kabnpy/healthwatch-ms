import { describe, expect, it } from "vitest"
import { can } from "./rbac"

describe("can", () => {
  it("grants all capabilities to superusers and Admins", () => {
    expect(can({ role: "Viewer", is_superuser: true }, "admin")).toBe(true)
    expect(can({ role: "Admin", is_superuser: false }, "admin")).toBe(true)
    expect(can({ role: "Admin", is_superuser: false }, "finance")).toBe(true)
    expect(can({ role: "Admin", is_superuser: false }, "agent")).toBe(true)
  })

  it("separates Agent and Finance capabilities", () => {
    expect(can({ role: "Agent", is_superuser: false }, "agent")).toBe(true)
    expect(can({ role: "Agent", is_superuser: false }, "finance")).toBe(false)
    expect(can({ role: "Agent", is_superuser: false }, "admin")).toBe(false)

    expect(can({ role: "Finance", is_superuser: false }, "finance")).toBe(true)
    expect(can({ role: "Finance", is_superuser: false }, "agent")).toBe(false)
    expect(can({ role: "Finance", is_superuser: false }, "admin")).toBe(false)
  })

  it("restricts Viewer to read-only staff capability and denies null user", () => {
    expect(can({ role: "Viewer", is_superuser: false }, "staff")).toBe(true)
    expect(can({ role: "Viewer", is_superuser: false }, "agent")).toBe(false)
    expect(can({ role: "Viewer", is_superuser: false }, "finance")).toBe(false)
    expect(can(null, "staff")).toBe(false)
  })
})
