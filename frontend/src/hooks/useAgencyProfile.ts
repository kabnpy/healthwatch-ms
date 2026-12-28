import {
  QueryClient,
  QueryClientContext,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import { useContext } from "react"

import { AgencyProfileService, type AgencyProfileUpdate } from "@/client"

export const AGENCY_BRANDING_QUERY_KEY = ["agency-branding"] as const
export const AGENCY_PROFILE_QUERY_KEY = ["agency-profile"] as const
export const SECURITY_AUDIT_LOGS_QUERY_KEY = ["security-audit-logs"] as const

const fallbackQueryClient = new QueryClient()

export function useAgencyBranding() {
  const existingClient = useContext(QueryClientContext)
  return useQuery(
    {
      queryKey: AGENCY_BRANDING_QUERY_KEY,
      queryFn: async () => {
        const res = await AgencyProfileService.profileReadPublicBranding()
        return res.data
      },
      enabled: Boolean(existingClient),
      staleTime: 5 * 60 * 1000,
      retry: false,
    },
    existingClient ?? fallbackQueryClient,
  )
}

export function useAgencyProfile() {
  return useQuery({
    queryKey: AGENCY_PROFILE_QUERY_KEY,
    queryFn: async () => {
      const res = await AgencyProfileService.profileReadAgencyProfile()
      return res.data
    },
  })
}

export function useUpdateAgencyProfile() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (body: AgencyProfileUpdate) => {
      const res = await AgencyProfileService.profileUpdateAgencyProfile({
        body,
      })
      return res.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: AGENCY_PROFILE_QUERY_KEY })
      queryClient.invalidateQueries({ queryKey: AGENCY_BRANDING_QUERY_KEY })
      queryClient.invalidateQueries({ queryKey: SECURITY_AUDIT_LOGS_QUERY_KEY })
    },
  })
}

export function useSecurityAuditLogs(params?: {
  skip?: number
  limit?: number
  event_type?: string
  target_type?: string
}) {
  return useQuery({
    queryKey: [...SECURITY_AUDIT_LOGS_QUERY_KEY, params ?? {}],
    queryFn: async () => {
      const res = await AgencyProfileService.profileReadSecurityAuditLogs({
        query: params,
      })
      return res.data
    },
  })
}
