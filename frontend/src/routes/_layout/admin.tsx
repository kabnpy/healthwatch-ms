import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Navigate } from "@tanstack/react-router"
import { Suspense } from "react"

import { type UserPublic, UsersService } from "@/client"
import AddUser from "@/components/Admin/AddUser"
import { AgencyProfileForm } from "@/components/Admin/AgencyProfileForm"
import { columns, type UserTableData } from "@/components/Admin/columns"
import { DataTable } from "@/components/Common/DataTable"
import { PageHeader } from "@/components/Common/PageHeader"
import PendingUsers from "@/components/Pending/PendingUsers"
import { Badge } from "@/components/ui/badge"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useSecurityAuditLogs } from "@/hooks/useAgencyProfile"
import useAuth from "@/hooks/useAuth"
import { can } from "@/lib/rbac"

function getUsersQueryOptions() {
  return {
    queryFn: async () =>
      (await UsersService.readUsers({ query: { skip: 0, limit: 100 } })).data,
    queryKey: ["users"],
  }
}

export const Route = createFileRoute("/_layout/admin")({
  component: Admin,
  head: () => ({
    meta: [
      {
        title: "Admin - Insurance Agency",
      },
    ],
  }),
})

function UsersTableContent() {
  const { user: currentUser } = useAuth()
  const { data: users } = useSuspenseQuery(getUsersQueryOptions())

  const tableData: UserTableData[] = users.data.map((user: UserPublic) => ({
    ...user,
    isCurrentUser: currentUser?.id === user.id,
  }))

  return <DataTable columns={columns} data={tableData} />
}

function UsersTable() {
  return (
    <Suspense fallback={<PendingUsers />}>
      <UsersTableContent />
    </Suspense>
  )
}

function SecurityAuditPanel() {
  const { data, isLoading } = useSecurityAuditLogs({ limit: 50 })

  if (isLoading) {
    return (
      <p className="text-sm text-muted-foreground">Loading audit logs...</p>
    )
  }

  const rows = data?.data ?? []
  if (rows.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No security or authority audit events recorded yet.
      </p>
    )
  }

  return (
    <div className="rounded-md border">
      <table className="w-full text-sm">
        <thead className="border-b bg-muted/40">
          <tr>
            <th className="px-3 py-2 text-left font-medium">Timestamp (UTC)</th>
            <th className="px-3 py-2 text-left font-medium">Event</th>
            <th className="px-3 py-2 text-left font-medium">Actor</th>
            <th className="px-3 py-2 text-left font-medium">Target</th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {rows.map((entry) => (
            <tr key={entry.id}>
              <td className="px-3 py-2 font-mono text-xs text-muted-foreground">
                {new Date(entry.created_at).toISOString()}
              </td>
              <td className="px-3 py-2">
                <Badge variant="outline">{entry.event_type}</Badge>
              </td>
              <td className="px-3 py-2 text-xs">
                {entry.actor_email ?? entry.actor_id ?? "System"}
              </td>
              <td className="px-3 py-2 font-mono text-xs text-muted-foreground">
                {entry.target_type}
                {entry.target_id ? ` · ${entry.target_id.slice(0, 8)}` : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Admin() {
  const { user: currentUser, isUserPending } = useAuth()

  if (isUserPending) return <p role="status">Loading permissions…</p>
  if (!can(currentUser, "admin")) {
    return <Navigate to="/" />
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow="Administration"
        title="Agency & Staff Administration"
        subtitle="Manage staff accounts, sensitive access permissions, and agency identity"
        actions={<AddUser />}
      />
      <Tabs defaultValue="users" className="w-full">
        <TabsList>
          <TabsTrigger value="users">Staff Users</TabsTrigger>
          <TabsTrigger value="agency">Agency Profile</TabsTrigger>
          <TabsTrigger value="audit">Security Audit</TabsTrigger>
        </TabsList>
        <TabsContent value="users" className="mt-4">
          <UsersTable />
        </TabsContent>
        <TabsContent value="agency" className="mt-4">
          <AgencyProfileForm />
        </TabsContent>
        <TabsContent value="audit" className="mt-4">
          <SecurityAuditPanel />
        </TabsContent>
      </Tabs>
    </div>
  )
}
