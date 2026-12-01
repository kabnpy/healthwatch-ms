import type { QueryClient } from "@tanstack/react-query"

export type DomainKey =
  | "clients"
  | "policies"
  | "renewals"
  | "documents"
  | "ledger"
  | "statements"

export type MutationDomain =
  | "client"
  | "policy"
  | "renewal"
  | "document"
  | "payment"
  | "invoice"

/**
 * Declarative cross-domain invalidation map.
 * Ensures policy, renewal, document, and ledger mutations refresh
 * dependent summaries, client active_policy_count, and statements.
 */
export const CROSS_DOMAIN_INVALIDATION_MAP: Record<
  MutationDomain,
  readonly DomainKey[]
> = {
  client: ["clients", "statements"],
  policy: ["policies", "clients", "renewals", "statements"],
  renewal: ["renewals", "policies", "clients", "statements"],
  document: ["documents", "policies", "ledger", "statements"],
  payment: ["ledger", "statements", "policies", "clients"],
  invoice: ["ledger", "statements", "policies"],
}

export async function invalidateDomain(
  queryClient: QueryClient,
  domain: MutationDomain,
): Promise<void> {
  const targets = CROSS_DOMAIN_INVALIDATION_MAP[domain]
  await Promise.all(
    targets.map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
  )
}
