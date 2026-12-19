// @vitest-environment jsdom
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { expect, it, vi } from "vitest"
import { ConfirmCommission } from "./ConfirmCommission"

const upload = vi.fn()
const confirm = vi.fn()
vi.mock("@/hooks/useDocuments", () => ({
  useUploadDocument: () => ({ mutate: upload }),
}))
vi.mock("@/hooks/useConfirmCommission", () => ({
  useConfirmCommission: () => ({ mutate: confirm }),
}))
vi.mock("@/hooks/useCustomToast", () => ({
  default: () => ({ showSuccessToast: vi.fn(), showErrorToast: vi.fn() }),
}))

it("waits for a policy-linked letter before submitting the effective date and reference", async () => {
  render(<ConfirmCommission id="ent-1" policyId="policy-1" />)
  fireEvent.click(screen.getByText("Record insurer confirmation"))
  fireEvent.change(screen.getByLabelText("Insurer reference"), {
    target: { value: " Letter 27 " },
  })
  fireEvent.change(screen.getByLabelText("Confirmation date"), {
    target: { value: "2025-02-01" },
  })
  const button = screen.getByText("Confirm earning")
  expect(button.hasAttribute("disabled")).toBe(true)
  upload.mockImplementationOnce((_, callbacks) =>
    callbacks.onSuccess({ id: "doc-1" }),
  )
  const file = new File(["letter"], "letter.pdf")
  fireEvent.change(screen.getByLabelText("Written confirmation"), {
    target: { files: [file] },
  })
  expect(upload.mock.calls[0][0]).toEqual({
    file,
    entity_id: "policy-1",
    entity_type: "Policy",
    document_type: "other",
    metadata: { filename: "letter.pdf", commission_entitlement_id: "ent-1" },
  })
  expect(button.hasAttribute("disabled")).toBe(false)
  fireEvent.submit(button.closest("form")!)
  await waitFor(() =>
    expect(confirm.mock.calls[0][0]).toEqual({
      document_id: "doc-1",
      confirmed_on: "2025-02-01",
      reference: "Letter 27",
    }),
  )
})
