import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  type InsurerCommissionConfirmation,
  SettlementsService,
} from "@/client"

export function useConfirmCommission(id: string) {
  const cache = useQueryClient()
  return useMutation({
    mutationFn: async (body: InsurerCommissionConfirmation) =>
      (
        await SettlementsService.confirmCommission({
          path: { entitlement_id: id },
          body,
        })
      ).data,
    onSuccess: async () => {
      await Promise.all([
        cache.invalidateQueries({ queryKey: ["commission-entitlements"] }),
        cache.invalidateQueries({ queryKey: ["agency-report", "t5"] }),
      ])
    },
  })
}
