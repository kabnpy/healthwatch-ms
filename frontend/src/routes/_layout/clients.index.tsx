import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { ExternalLink, Mail, Phone, Search, Users } from "lucide-react"
import { useMemo, useState } from "react"
import { ClientsService } from "@/client"
import { AddClient } from "@/components/Clients/AddClient"
import { ClientImportDialog } from "@/components/Clients/ClientImportDialog"
import { ClientsTableSkeleton } from "@/components/Clients/ClientsTableSkeleton"
import { type ClientRow, columns } from "@/components/Clients/columns"
import { DataTable } from "@/components/Common/DataTable"
import { EmptyState } from "@/components/Common/EmptyState"
import { PageHeader } from "@/components/Common/PageHeader"
import { QueryErrorBanner } from "@/components/Common/QueryErrorBanner"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { clientDataQueries } from "@/data/client"
import { queryClient } from "@/queryClient"

export const Route = createFileRoute("/_layout/clients/")({
  component: Clients,
  loader: () =>
    queryClient.ensureQueryData(
      clientDataQueries.clients.list({ skip: 0, limit: 100 }),
    ),
  head: () => ({
    meta: [
      {
        title: "Clients - Insurance Agency",
      },
    ],
  }),
})

type ClientTypeFilter = "All" | "Individual" | "Corporate"
type ClientStatusFilter = "All" | "enquiry" | "active"

const CLIENT_TYPE_OPTIONS: ClientTypeFilter[] = [
  "All",
  "Individual",
  "Corporate",
]
const CLIENT_STATUS_OPTIONS: Array<{
  value: ClientStatusFilter
  label: string
}> = [
  { value: "All", label: "All Stages" },
  { value: "enquiry", label: "Enquiries" },
  { value: "active", label: "Active" },
]

function ClientsTable() {
  const [clientTypeFilter, setClientTypeFilter] =
    useState<ClientTypeFilter>("All")
  const [statusFilter, setStatusFilter] = useState<ClientStatusFilter>("All")
  const [unifiedSearch, setUnifiedSearch] = useState("")
  const [mobileSearch, setMobileSearch] = useState("")

  const trimmedQuery = unifiedSearch.trim()
  const listQuery = useQuery({
    ...clientDataQueries.clients.list({ skip: 0, limit: 100 }),
    enabled: !trimmedQuery,
  })
  const searchQuery = useQuery({
    queryKey: ["clients", "search", trimmedQuery],
    queryFn: async () =>
      (await ClientsService.searchClients({ query: { q: trimmedQuery } })).data,
    enabled: Boolean(trimmedQuery),
  })
  const activeQuery = trimmedQuery ? searchQuery : listQuery
  const { data: clients, isLoading, isError, refetch } = activeQuery

  const enrichedClients: ClientRow[] = useMemo(() => {
    return (clients?.data ?? []).map((client) => ({
      ...client,
      activePoliciesCount: client.active_policy_count ?? 0,
    }))
  }, [clients?.data])

  const filteredClients = useMemo(() => {
    return enrichedClients.filter((client) => {
      if (
        clientTypeFilter !== "All" &&
        client.client_type !== clientTypeFilter
      ) {
        return false
      }
      if (
        statusFilter !== "All" &&
        ((client as any).status ?? "active") !== statusFilter
      ) {
        return false
      }
      return true
    })
  }, [enrichedClients, clientTypeFilter, statusFilter])

  const mobileFilteredClients = useMemo(() => {
    const q = mobileSearch.trim().toLowerCase()
    if (!q) return filteredClients
    return filteredClients.filter(
      (c) =>
        c.name.toLowerCase().includes(q) ||
        (c.kra_pin ?? "").toLowerCase().includes(q) ||
        (c.email?.toLowerCase().includes(q) ?? false) ||
        c.phone.toLowerCase().includes(q),
    )
  }, [filteredClients, mobileSearch])

  if (isLoading) {
    return <ClientsTableSkeleton />
  }

  if (isError || !clients) {
    return (
      <QueryErrorBanner
        message="Failed to load clients. Please try again."
        onRetry={() => void refetch()}
      />
    )
  }

  if (clients.data.length === 0 && !trimmedQuery) {
    return (
      <EmptyState
        title="No clients found"
        description="Add a new client to get started"
        icon={Users}
      />
    )
  }

  const clientTypeToolbar = (
    <div className="flex flex-wrap items-center gap-2">
      <div className="relative w-full sm:w-72">
        <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          placeholder="Search name, phone, PIN, policy #, or reg..."
          value={unifiedSearch}
          onChange={(e) => setUnifiedSearch(e.target.value)}
          className="pl-9 h-9 text-xs"
        />
      </div>
      <div
        role="group"
        aria-label="Client Type"
        className="flex items-center gap-1 rounded-md border bg-muted/40 p-1"
      >
        {CLIENT_TYPE_OPTIONS.map((option) => (
          <Button
            key={option}
            type="button"
            size="sm"
            variant={clientTypeFilter === option ? "default" : "ghost"}
            className="h-7 px-3 text-xs"
            onClick={() => setClientTypeFilter(option)}
          >
            {option}
          </Button>
        ))}
      </div>
      <div
        role="group"
        aria-label="Intake Stage"
        className="flex items-center gap-1 rounded-md border bg-muted/40 p-1"
      >
        {CLIENT_STATUS_OPTIONS.map((opt) => (
          <Button
            key={opt.value}
            type="button"
            size="sm"
            variant={statusFilter === opt.value ? "default" : "ghost"}
            className="h-7 px-3 text-xs"
            onClick={() => setStatusFilter(opt.value)}
          >
            {opt.label}
          </Button>
        ))}
      </div>
    </div>
  )

  return (
    <>
      <div className="hidden md:block">
        <DataTable
          columns={columns}
          data={filteredClients}
          searchPlaceholder="Search clients..."
          toolbar={clientTypeToolbar}
        />
      </div>

      <div className="flex flex-col gap-4 md:hidden">
        <div className="flex flex-col gap-3">
          <div className="relative w-full">
            <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
            <Input
              placeholder="Search clients..."
              value={mobileSearch}
              onChange={(e) => setMobileSearch(e.target.value)}
              className="pl-9 h-9"
            />
          </div>
          {clientTypeToolbar}
        </div>

        {mobileFilteredClients.length === 0 ? (
          <div className="rounded-md border p-8 text-center text-sm text-muted-foreground">
            No results found.
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            {mobileFilteredClients.map((client) => (
              <Card key={client.id} className="gap-3 py-4">
                <CardHeader className="flex flex-row items-start justify-between gap-2 space-y-0 px-4 pb-0">
                  <div className="min-w-0 flex-1">
                    <Link
                      to="/clients/$clientId/policies"
                      params={{ clientId: client.id }}
                      className="font-semibold text-primary hover:underline inline-flex items-center gap-1.5 break-words"
                    >
                      <span>{client.name}</span>
                      <ExternalLink className="size-3.5 shrink-0 opacity-60" />
                    </Link>
                    <p className="font-mono text-xs text-muted-foreground mt-0.5">
                      {client.kra_pin}
                    </p>
                  </div>
                  <Badge variant="secondary" className="shrink-0">
                    {client.client_type}
                  </Badge>
                </CardHeader>

                <CardContent className="flex flex-col gap-3 px-4">
                  <div className="flex flex-col gap-1 text-xs text-muted-foreground">
                    <div className="flex items-center gap-2 min-w-0">
                      <Mail className="size-3.5 shrink-0" />
                      <span className="truncate">
                        {client.email || (
                          <span className="text-muted-foreground italic text-xs">
                            N/A
                          </span>
                        )}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <Phone className="size-3.5 shrink-0" />
                      <span>{client.phone}</span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between border-t pt-3 text-xs">
                    <span className="text-muted-foreground">
                      Active Policies:{" "}
                      <span className="tabular-nums font-semibold text-foreground">
                        {client.activePoliciesCount}
                      </span>
                    </span>
                    <div className="flex items-center gap-2">
                      <Link
                        to="/clients/$clientId/policies"
                        params={{ clientId: client.id }}
                        className="font-medium text-primary hover:underline"
                      >
                        View Hub
                      </Link>
                      <Link
                        to="/clients/$clientId/settings"
                        params={{ clientId: client.id }}
                        className="font-medium text-muted-foreground hover:text-foreground hover:underline"
                      >
                        Edit
                      </Link>
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </>
  )
}

function Clients() {
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Client Portfolio Management"
        title="Clients"
        subtitle="Manage client profiles, enquiries, batch imports, and servicing records"
        actions={
          <div className="flex items-center gap-2">
            <ClientImportDialog />
            <AddClient />
          </div>
        }
      />
      <ClientsTable />
    </div>
  )
}
