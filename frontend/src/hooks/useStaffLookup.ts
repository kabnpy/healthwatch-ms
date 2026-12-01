import { useQuery } from "@tanstack/react-query"
import { UsersService } from "@/client"

/**
 * Fetches staff users for resolving author IDs to display names.
 */
export function useStaffLookup() {
  return useQuery({
    queryKey: ["users", "staff-lookup"],
    queryFn: async () =>
      (await UsersService.readUsers({ query: { limit: 100 } })).data,
    staleTime: 5 * 60 * 1000,
  })
}
