import { useQuery } from "@tanstack/react-query"
import { DashboardService } from "@/client"
import { clientDataQueries } from "@/data/client"

/**
 * Loads command-palette datasets only when the palette is open (`enabled: open`),
 * sourcing expiring policies from the server-side dashboard summary seam.
 */
export function useCommandMenuData(open: boolean) {
  const clientsQuery = useQuery({
    ...clientDataQueries.clients.list({ skip: 0, limit: 50 }),
    enabled: open,
  })

  const policiesQuery = useQuery({
    ...clientDataQueries.policies.list({
      clientId: undefined,
      skip: 0,
      limit: 100,
    }),
    enabled: open,
  })

  const invoicesQuery = useQuery({
    ...clientDataQueries.ledger.invoices({
      clientId: undefined,
      skip: 0,
      limit: 50,
    }),
    enabled: open,
  })

  const paymentsQuery = useQuery({
    ...clientDataQueries.ledger.payments({
      clientId: undefined,
      skip: 0,
      limit: 50,
    }),
    enabled: open,
  })

  const dashboardSummaryQuery = useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: async () => (await DashboardService.readDashboardSummary()).data,
    enabled: open,
  })

  return {
    clients: clientsQuery.data?.data ?? [],
    policies: policiesQuery.data?.data ?? [],
    invoices: invoicesQuery.data?.data ?? [],
    payments: paymentsQuery.data?.data ?? [],
    expiringPolicies: dashboardSummaryQuery.data?.expiring_30 ?? [],
  }
}
