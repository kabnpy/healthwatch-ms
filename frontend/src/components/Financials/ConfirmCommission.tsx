import { zodResolver } from "@hookform/resolvers/zod"
import { Controller, useForm } from "react-hook-form"
import { z } from "zod"
import { Button } from "@/components/ui/button"
import { Field, FieldError, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { useConfirmCommission } from "@/hooks/useConfirmCommission"
import useCustomToast from "@/hooks/useCustomToast"
import { useUploadDocument } from "@/hooks/useDocuments"

const confirmation = z.object({
  reference: z.string().trim().min(1, "Enter the insurer reference.").max(128),
  confirmed_on: z.iso.date("Enter the date on the insurer letter."),
  document_id: z.string().min(1, "Upload the insurer letter."),
})

export function ConfirmCommission({
  id,
  policyId,
}: {
  id: string
  policyId: string
}) {
  const upload = useUploadDocument()
  const confirm = useConfirmCommission(id)
  const { showSuccessToast } = useCustomToast()
  const {
    control,
    handleSubmit,
    setError,
    watch,
    formState: { errors },
  } = useForm({
    resolver: zodResolver(confirmation),
    defaultValues: { reference: "", confirmed_on: "", document_id: "" },
    mode: "onChange",
  })
  const values = watch()
  return (
    <details className="w-full">
      <summary className="cursor-pointer font-medium">
        Record insurer confirmation
      </summary>
      <form
        noValidate
        className="mt-2 grid gap-2 sm:grid-cols-2"
        onSubmit={handleSubmit((body) => {
          confirm.mutate(body, {
            onSuccess: () => showSuccessToast("Commission confirmed."),
            onError: () =>
              setError("root", {
                message:
                  "Check the policy, confirmation date and evidence, then retry.",
              }),
          })
        })}
      >
        {(["reference", "confirmed_on"] as const).map((name) => (
          <Controller
            key={name}
            control={control}
            name={name}
            render={({ field, fieldState }) => (
              <Field data-invalid={fieldState.invalid}>
                <FieldLabel htmlFor={name + id}>
                  {name === "reference"
                    ? "Insurer reference"
                    : "Confirmation date"}
                </FieldLabel>
                <Input
                  {...field}
                  id={name + id}
                  type={name === "reference" ? "text" : "date"}
                  required
                  maxLength={128}
                  aria-invalid={fieldState.invalid}
                />
                <FieldError errors={[fieldState.error]} />
              </Field>
            )}
          />
        ))}
        <Controller
          control={control}
          name="document_id"
          render={({ field, fieldState }) => (
            <Field data-invalid={fieldState.invalid}>
              <FieldLabel htmlFor={`letter${id}`}>
                Written confirmation
              </FieldLabel>
              <Input
                id={`letter${id}`}
                type="file"
                required
                ref={field.ref}
                aria-invalid={fieldState.invalid}
                disabled={upload.isPending || confirm.isPending}
                onChange={(event) => {
                  field.onChange("")
                  const file = event.target.files?.[0]
                  if (file)
                    upload.mutate(
                      {
                        file,
                        entity_id: policyId,
                        entity_type: "Policy",
                        document_type: "other",
                        metadata: {
                          filename: file.name,
                          commission_entitlement_id: id,
                        },
                      },
                      {
                        onSuccess: (doc) => field.onChange(doc.id),
                        onError: () =>
                          setError("document_id", {
                            message:
                              "Upload failed. Select the insurer letter again.",
                          }),
                      },
                    )
                }}
              />
              {!upload.isPending && <FieldError errors={[fieldState.error]} />}
            </Field>
          )}
        />
        <Button
          className="self-end"
          type="submit"
          disabled={
            !confirmation.safeParse(values).success ||
            upload.isPending ||
            confirm.isPending
          }
        >
          Confirm earning
        </Button>
        <FieldError errors={[errors.root]} />
      </form>
    </details>
  )
}
