import { zodResolver } from "@hookform/resolvers/zod"
import { ArrowLeft } from "lucide-react"
import { useEffect, useMemo } from "react"
import { Controller, useForm } from "react-hook-form"
import { z } from "zod"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Field, FieldError, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { useProducts } from "@/hooks/useCatalog"
import { useDebouncedQuoteQuery } from "@/hooks/usePolicies"
import type {
  EnhancedProduct,
  WizardExtensions,
  WizardFinancials,
} from "@/types/insurance"
import { buildQuoteRiskDetails } from "@/utils/coverSnapshot"
import { classifyProduct, deriveQuoteFinancials } from "./policyWizard"

const financialsSchema = z.object({
  financials: z.object({
    rate: z.coerce.number().min(0),
    basicRate: z.coerce.number().optional(),
    isHighEnd: z.boolean().optional(),
    startDate: z.string(),
    duration: z.coerce.number().default(12),
  }),
  extensions: z.object({
    pvt: z.boolean().default(false),
    excessProtector: z.boolean().default(false),
    passengerLiability: z.boolean().default(false),
    omRescuePlus: z.boolean().default(false),
  }),
})

interface StepFinancialsProps {
  defaultValues: {
    financials: WizardFinancials
    extensions: WizardExtensions
  }
  onNext: (data: any) => void
  onBack: () => void
  onSumInsuredChange?: (value: number) => void
  productId: string
  sum_insured: number
}

export function StepFinancials({
  defaultValues,
  onNext,
  onBack,
  onSumInsuredChange,
  productId,
  sum_insured,
}: StepFinancialsProps) {
  const { data: productsData } = useProducts()

  const handleSumInsuredChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const raw = e.target.value.replace(/[^0-9]/g, "")
    const num = Number(raw) || 0
    onSumInsuredChange?.(num)
  }

  const selectedProduct = useMemo(() => {
    return productsData?.data.find((p) => p.id === productId) as
      | EnhancedProduct
      | undefined
  }, [productId, productsData])

  const form = useForm({
    resolver: zodResolver(financialsSchema),
    defaultValues: {
      financials: {
        rate: defaultValues.financials?.rate || 0,
        basicRate: defaultValues.financials?.basicRate || 0,
        isHighEnd: defaultValues.financials?.isHighEnd || false,
        startDate:
          defaultValues.financials?.startDate ||
          new Date().toISOString().split("T")[0],
        duration: defaultValues.financials?.duration || 12,
      },
      extensions: {
        pvt: defaultValues.extensions?.pvt || false,
        excessProtector: defaultValues.extensions?.excessProtector || false,
        passengerLiability:
          defaultValues.extensions?.passengerLiability || false,
        omRescuePlus: defaultValues.extensions?.omRescuePlus || false,
      },
    },
  })

  const watchedValues = form.watch() as any
  const financials = watchedValues.financials || {}
  const extensions = watchedValues.extensions || {}

  const { isPA, isMotor, isMotorPrivate, isManual } =
    classifyProduct(selectedProduct)

  // 1. Debounced Backend Quote (shared query cache with StepReview)
  const quoteRequest = useMemo(() => {
    if (!productId) return null
    return {
      product_id: productId,
      inputs: buildQuoteRiskDetails({
        sumInsured: sum_insured,
        rate: financials.rate || 0,
        extensions,
      }),
    }
  }, [productId, sum_insured, financials.rate, extensions])

  const quoteQuery = useDebouncedQuoteQuery(quoteRequest, 500)

  // 2. authoritative source of truth
  const breakdown = quoteQuery.data
  const isQuotePending = quoteQuery.isLoading || quoteQuery.isFetching
  const calcDetail = (quoteQuery.data?.calculation_detail ?? {}) as Record<
    string,
    unknown
  >
  const benefits = Array.isArray(calcDetail.benefits)
    ? (calcDetail.benefits as Array<{ name: string; amount: number | string }>)
    : []

  // Auto-set rate for Motor Private
  useEffect(() => {
    if (!breakdown) return
    const derived = deriveQuoteFinancials({
      breakdown,
      sumInsured: sum_insured,
      currentRate: financials.rate,
      isMotorPrivate,
    })

    if (derived.effectiveRate !== undefined) {
      form.setValue("financials.rate", derived.effectiveRate)
    }
    if (derived.basicRate !== undefined) {
      form.setValue("financials.basicRate", derived.basicRate)
    }
    if (derived.isHighEnd !== undefined) {
      form.setValue("financials.isHighEnd", derived.isHighEnd)
    }
  }, [isMotorPrivate, sum_insured, financials.rate, form.setValue, breakdown])

  const isHighEnd = Boolean(calcDetail.is_high_end)

  // High-End Logic: Auto-select included benefits
  useEffect(() => {
    if (isHighEnd) {
      if (!extensions.pvt) form.setValue("extensions.pvt", true)
      if (!extensions.excessProtector)
        form.setValue("extensions.excessProtector", true)
    }
  }, [isHighEnd, extensions.excessProtector, extensions.pvt, form.setValue])

  return (
    <form onSubmit={form.handleSubmit(onNext)} className="space-y-8">
      <div className="space-y-1">
        <h3 className="text-lg font-bold tracking-tight">
          Financials & Coverage
        </h3>
        <p className="text-sm text-muted-foreground">
          Review the insured value and define the duration of protection.
        </p>
      </div>

      <div className="space-y-8">
        {/* Inputs Section */}
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {!isPA && (
              <div className="space-y-2">
                <FieldLabel htmlFor="wizard-sum-insured">
                  Sum Insured (KES)
                </FieldLabel>
                <Input
                  type="text"
                  id="wizard-sum-insured"
                  value={(Number(sum_insured) || 0).toLocaleString()}
                  onChange={handleSumInsuredChange}
                  className="h-12 text-base font-bold"
                />
                <p className="text-[10px] text-muted-foreground">
                  Define the authoritative value of the asset.
                </p>
              </div>
            )}
            <Controller
              control={form.control as any}
              name="financials.rate"
              render={({ field, fieldState }) => (
                <Field data-invalid={fieldState.invalid}>
                  <FieldLabel>
                    {isPA ? "Premium (Flat Amount)" : "Applied Rate (%)"}
                  </FieldLabel>
                  <Input
                    type="number"
                    step="0.01"
                    {...field}
                    value={field.value || 0}
                    readOnly={!!isMotorPrivate && !isManual}
                    className={`h-12 text-base ${isMotorPrivate && !isManual ? "bg-muted/50" : ""}`}
                  />
                  {fieldState.invalid && (
                    <FieldError errors={[fieldState.error]} />
                  )}
                </Field>
              )}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 border-t pt-6">
            <Controller
              control={form.control as any}
              name="financials.startDate"
              render={({ field, fieldState }) => (
                <Field data-invalid={fieldState.invalid}>
                  <FieldLabel>Coverage Start Date</FieldLabel>
                  <Input
                    type="date"
                    {...field}
                    value={field.value || ""}
                    className="h-12 text-base"
                  />
                  {fieldState.invalid && (
                    <FieldError errors={[fieldState.error]} />
                  )}
                </Field>
              )}
            />
            <Controller
              control={form.control as any}
              name="financials.duration"
              render={({ field, fieldState }) => (
                <Field data-invalid={fieldState.invalid}>
                  <FieldLabel>Policy Duration (Months)</FieldLabel>
                  <Input
                    type="number"
                    {...field}
                    value={field.value || 12}
                    className="h-12 text-base"
                  />
                  {fieldState.invalid && (
                    <FieldError errors={[fieldState.error]} />
                  )}
                </Field>
              )}
            />
          </div>

          {isMotor && (
            <div className="space-y-4">
              <div className="flex justify-between items-center">
                <h3 className="text-sm font-semibold uppercase text-muted-foreground tracking-wider">
                  Benefits (Extensions)
                </h3>
                {isHighEnd && (
                  <span className="text-xs bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded font-bold uppercase tracking-wider">
                    High-End: All Inclusive
                  </span>
                )}
              </div>

              <div className="space-y-3 border rounded-md p-4 bg-muted/10">
                <Controller
                  control={form.control as any}
                  name="extensions.pvt"
                  render={({ field, fieldState }) => (
                    <Field
                      data-invalid={fieldState.invalid}
                      orientation="horizontal"
                      className="flex items-center justify-between space-y-0 rounded-lg p-2 border bg-card"
                    >
                      <FieldLabel className="text-sm cursor-pointer w-full">
                        Political Violence & Terrorism (0.25%)
                        {isHighEnd && (
                          <span className="ml-2 text-[10px] font-bold text-emerald-600 block">
                            (INCLUDED)
                          </span>
                        )}
                      </FieldLabel>
                      <Checkbox
                        checked={!!field.value}
                        onCheckedChange={field.onChange}
                        disabled={isHighEnd}
                      />
                    </Field>
                  )}
                />
                <Controller
                  control={form.control as any}
                  name="extensions.excessProtector"
                  render={({ field, fieldState }) => (
                    <Field
                      data-invalid={fieldState.invalid}
                      orientation="horizontal"
                      className="flex items-center justify-between space-y-0 rounded-lg p-2 border bg-card"
                    >
                      <FieldLabel className="text-sm cursor-pointer w-full">
                        Excess Protector (0.25%)
                        {isHighEnd && (
                          <span className="ml-2 text-[10px] font-bold text-emerald-600 block">
                            (INCLUDED)
                          </span>
                        )}
                      </FieldLabel>
                      <Checkbox
                        checked={!!field.value}
                        onCheckedChange={field.onChange}
                        disabled={isHighEnd}
                      />
                    </Field>
                  )}
                />
                {isMotorPrivate && (
                  <Controller
                    control={form.control as any}
                    name="extensions.passengerLiability"
                    render={({ field, fieldState }) => (
                      <Field
                        data-invalid={fieldState.invalid}
                        orientation="horizontal"
                        className="flex items-center justify-between space-y-0 rounded-lg p-2 border bg-card"
                      >
                        <FieldLabel className="text-sm cursor-pointer w-full">
                          Passenger Liability (KES 500)
                        </FieldLabel>
                        <Checkbox
                          checked={!!field.value}
                          onCheckedChange={field.onChange}
                        />
                      </Field>
                    )}
                  />
                )}
                {isMotorPrivate && (
                  <Controller
                    control={form.control as any}
                    name="extensions.omRescuePlus"
                    render={({ field, fieldState }) => (
                      <Field
                        data-invalid={fieldState.invalid}
                        orientation="horizontal"
                        className="flex items-center justify-between space-y-0 rounded-lg p-2 border bg-card"
                      >
                        <FieldLabel className="text-sm cursor-pointer w-full">
                          OM Rescue Plus (KES 1,000)
                        </FieldLabel>
                        <Checkbox
                          checked={!!field.value}
                          onCheckedChange={field.onChange}
                        />
                      </Field>
                    )}
                  />
                )}
              </div>
            </div>
          )}
        </div>

        {/* Preview Section */}
        <div className="bg-card text-card-foreground rounded-lg p-6 shadow-xl border border-border">
          <div className="flex items-center justify-between border-b border-border pb-4 mb-4">
            <h3 className="font-bold text-sm uppercase tracking-widest text-muted-foreground">
              Premium Preview
            </h3>
            <div className="text-right text-[10px] font-mono text-muted-foreground flex items-center gap-2">
              {isQuotePending && (
                <span className="h-2 w-2 rounded-full bg-amber-500 animate-pulse" />
              )}
              {breakdown ? "AUTHORITATIVE MATH" : "ESTIMATED"}
            </div>
          </div>

          <div className="space-y-6">
            {!breakdown && !isQuotePending ? (
              <div className="py-12 text-center space-y-2">
                <p className="text-slate-500 text-xs uppercase tracking-widest font-bold">
                  Awaiting Input
                </p>
                <p className="text-slate-600 text-[10px] italic">
                  Enter sum insured to generate authoritative quote
                </p>
              </div>
            ) : (
              <>
                <div className="space-y-3">
                  <div className="flex justify-between items-center text-sm">
                    <div className="flex flex-col">
                      <span className="text-slate-400">
                        {isPA ? "Base Premium" : "Basic Premium"}
                      </span>
                      {isMotorPrivate && (
                        <span className="text-[10px] text-slate-500 font-mono">
                          Applied Rate:{" "}
                          {(financials as any).basicRate || financials.rate}%
                        </span>
                      )}
                    </div>
                    <span
                      className={`font-mono font-bold ${
                        isQuotePending ? "opacity-40" : ""
                      }`}
                    >
                      {breakdown
                        ? Number(breakdown.net_premium).toLocaleString(
                            undefined,
                            {
                              minimumFractionDigits: 2,
                            },
                          )
                        : "0.00"}
                    </span>
                  </div>

                  <div className="space-y-1">
                    <span className="text-[10px] font-bold uppercase text-slate-500 tracking-tight">
                      Benefits
                    </span>
                    {benefits.length > 0 ? (
                      benefits.map((benefit) => (
                        <div
                          key={benefit.name}
                          className={`flex justify-between text-xs py-1 border-b border-slate-800 last:border-0 ${
                            isQuotePending ? "opacity-40" : ""
                          }`}
                        >
                          <span className="text-slate-300 italic">
                            {benefit.name}
                          </span>
                          <span className="font-mono">
                            {Number(benefit.amount).toLocaleString(undefined, {
                              minimumFractionDigits: 2,
                            })}
                          </span>
                        </div>
                      ))
                    ) : (
                      <p className="text-[10px] text-slate-600 italic">
                        No additional benefits included.
                      </p>
                    )}
                  </div>
                </div>

                <div className="space-y-4 border-t border-slate-800 pt-4">
                  <div className="bg-slate-800/50 p-3 rounded space-y-2">
                    {breakdown ? (
                      (
                        [
                          ["Training Levy", breakdown.training_levy],
                          ["PHCF", breakdown.phcf],
                          ["Stamp Duty", breakdown.stamp_duty],
                        ] as const
                      ).map(([label, amount]) => (
                        <div
                          key={label}
                          className={`flex justify-between text-xs ${
                            isQuotePending ? "opacity-40" : ""
                          }`}
                        >
                          <span className="text-slate-400">
                            {label.toUpperCase()}
                          </span>
                          <span className="font-mono text-slate-300">
                            {Number(amount).toLocaleString(undefined, {
                              minimumFractionDigits: 2,
                            })}
                          </span>
                        </div>
                      ))
                    ) : (
                      <div className="text-[10px] text-slate-600 italic py-2">
                        Taxes will be calculated on quote
                      </div>
                    )}
                  </div>

                  <div className="pt-2 border-t border-slate-700">
                    <div className="flex justify-between items-baseline">
                      <span className="text-xs font-bold text-slate-400 uppercase">
                        Total Amount
                      </span>
                      <div className="text-right">
                        <span
                          className={`text-2xl font-black text-emerald-400 font-mono ${
                            isQuotePending ? "opacity-40" : ""
                          }`}
                        >
                          <span className="text-sm font-normal mr-1">KES</span>
                          {breakdown
                            ? Number(breakdown.total_premium).toLocaleString(
                                undefined,
                                {
                                  minimumFractionDigits: 2,
                                },
                              )
                            : "0.00"}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      <div className="flex justify-between pt-6 border-t mt-4">
        <Button type="button" variant="outline" onClick={onBack} size="lg">
          <ArrowLeft className="h-4 w-4 mr-2" /> Back: Asset Details
        </Button>
        <Button type="submit" size="lg" className="px-10">
          Next: Review & Issue
        </Button>
      </div>
    </form>
  )
}
