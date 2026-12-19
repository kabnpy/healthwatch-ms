import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { ClipboardList, Plus, RefreshCw } from "lucide-react"
import { useState } from "react"
import {
  type ApiError,
  type WorkQueueCategory,
  WorkQueueService,
  type WorkQueueStatus,
} from "@/client"
import { EmptyState } from "@/components/Common/EmptyState"
import { PageHeader } from "@/components/Common/PageHeader"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useClients } from "@/hooks/useClients"
import useCustomToast from "@/hooks/useCustomToast"
import { useStaffLookup } from "@/hooks/useStaffLookup"

export const Route = createFileRoute("/_layout/work-queue")({
  component: WorkQueuePage,
  head: () => ({
    meta: [{ title: "Work Queue & Expiry Desk - Insurance Agency" }],
  }),
})

const CATEGORIES: WorkQueueCategory[] = [
  "expiry",
  "overdue_renewal",
  "quotation_decision",
  "placement_confirmation",
  "missing_document",
  "payment_verification",
  "outstanding_premium",
  "claim",
  "general_followup",
]

function WorkQueuePage() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { data: clientsData } = useClients(0, 200)
  const { data: staffData } = useStaffLookup()

  const [categoryFilter, setCategoryFilter] = useState<string>("all")
  const [statusFilter, setStatusFilter] = useState<string>("open")
  const [newCategory, setNewCategory] =
    useState<WorkQueueCategory>("general_followup")
  const [newClientId, setNewClientId] = useState("")
  const [newAction, setNewAction] = useState("")
  const [newDueDate, setNewDueDate] = useState(
    new Date().toISOString().slice(0, 10),
  )

  const { data: expiryDesk, refetch: refetchExpiry } = useQuery({
    queryKey: ["work-queue-expiry-desk"],
    queryFn: async () => (await WorkQueueService.queueReadExpiryDesk()).data,
  })

  const { data: queueData, refetch: refetchQueue } = useQuery({
    queryKey: ["work-queue-items", categoryFilter, statusFilter],
    queryFn: async () =>
      (
        await WorkQueueService.queueReadWorkQueue({
          query: {
            ...(categoryFilter !== "all"
              ? { category: categoryFilter as WorkQueueCategory }
              : {}),
            ...(statusFilter !== "all"
              ? { status: statusFilter as WorkQueueStatus }
              : {}),
          },
        })
      ).data,
  })

  const createMutation = useMutation({
    mutationFn: async () =>
      (
        await WorkQueueService.queueCreateWorkQueueItem({
          body: {
            category: newCategory,
            client_id: newClientId,
            next_action: newAction.trim(),
            due_date: newDueDate,
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["work-queue-items"] })
      setNewAction("")
      showSuccessToast("Follow-up task added to Work Queue.")
    },
    onError: (err: ApiError) => {
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to create work queue item",
      )
    },
  })

  const updateMutation = useMutation({
    mutationFn: async ({
      id,
      status,
      owner_id,
    }: {
      id: string
      status?: WorkQueueStatus
      owner_id?: string
    }) =>
      (
        await WorkQueueService.queueUpdateWorkQueueItem({
          path: { id },
          body: {
            ...(status ? { status } : {}),
            ...(owner_id
              ? { owner_id, reassignment_reason: "Desk handover" }
              : {}),
          },
        })
      ).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["work-queue-items"] })
      showSuccessToast("Work queue item updated.")
    },
    onError: (err: ApiError) => {
      showErrorToast(
        (err.response?.data as { detail?: string })?.detail ||
          "Unable to update work queue item",
      )
    },
  })

  const staffList = staffData?.data ?? []
  const clientNameMap = new Map(
    (clientsData?.data ?? []).map((c) => [c.id, c.name]),
  )

  return (
    <div className="flex flex-col gap-6 pb-12">
      <PageHeader
        eyebrow="Agency Operations"
        title="Work Queue & Expiry Desk"
        subtitle="Track upcoming expiries across horizon buckets and manage operational follow-ups with handover history."
        actions={
          <Button
            variant="outline"
            size="sm"
            className="gap-1.5"
            onClick={() => {
              void refetchExpiry()
              void refetchQueue()
            }}
          >
            <RefreshCw className="size-3.5" />
            Refresh
          </Button>
        }
      />

      <Tabs defaultValue="queue" className="w-full">
        <TabsList variant="line" className="border-b">
          <TabsTrigger value="queue">Operational Work Queue</TabsTrigger>
          <TabsTrigger value="expiry-desk">Expiry Horizon Desk</TabsTrigger>
        </TabsList>

        <TabsContent value="queue" className="pt-4 space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="text-sm">New Follow-Up Task</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-1 sm:grid-cols-5 gap-2">
              <Select
                value={newCategory}
                onValueChange={(v) => setNewCategory(v as WorkQueueCategory)}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {CATEGORIES.map((c) => (
                    <SelectItem key={c} value={c}>
                      {c.replace(/_/g, " ")}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <Select
                value={newClientId}
                onValueChange={(v) => setNewClientId(v ?? "")}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue placeholder="Select client..." />
                </SelectTrigger>
                <SelectContent>
                  {(clientsData?.data ?? []).map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <Input
                value={newAction}
                onChange={(e) => setNewAction(e.target.value)}
                placeholder="Next action..."
                className="h-8 text-xs sm:col-span-2"
              />

              <div className="flex items-center gap-2">
                <Input
                  type="date"
                  value={newDueDate}
                  onChange={(e) => setNewDueDate(e.target.value)}
                  className="h-8 text-xs font-mono"
                />
                <Button
                  type="button"
                  size="sm"
                  className="h-8 shrink-0 gap-1"
                  disabled={
                    !newClientId ||
                    !newAction.trim() ||
                    createMutation.isPending
                  }
                  onClick={() => createMutation.mutate()}
                >
                  <Plus className="size-3.5" />
                  Add
                </Button>
              </div>
            </CardContent>
          </Card>

          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <Label className="text-xs">Category</Label>
              <Select
                value={categoryFilter}
                onValueChange={(v) => setCategoryFilter(v ?? "all")}
              >
                <SelectTrigger className="h-8 w-44 text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Categories</SelectItem>
                  {CATEGORIES.map((c) => (
                    <SelectItem key={c} value={c}>
                      {c.replace(/_/g, " ")}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="flex items-center gap-2">
              <Label className="text-xs">Status</Label>
              <Select
                value={statusFilter}
                onValueChange={(v) => setStatusFilter(v ?? "all")}
              >
                <SelectTrigger className="h-8 w-36 text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All</SelectItem>
                  <SelectItem value="open">Open</SelectItem>
                  <SelectItem value="in_progress">In Progress</SelectItem>
                  <SelectItem value="completed">Completed</SelectItem>
                  <SelectItem value="cancelled">Cancelled</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {(queueData?.data ?? []).length === 0 ? (
            <EmptyState
              title="No work queue items match this filter"
              description="Create a follow-up item above or switch status filters."
              icon={ClipboardList}
            />
          ) : (
            <div className="space-y-2">
              {queueData?.data.map((item) => (
                <Card key={item.id}>
                  <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="outline">
                          {item.category.replace(/_/g, " ")}
                        </Badge>
                        <Badge
                          variant={
                            item.status === "completed"
                              ? "secondary"
                              : "default"
                          }
                        >
                          {item.status}
                        </Badge>
                        <span className="font-semibold">
                          {clientNameMap.get(item.client_id) || item.client_id}
                        </span>
                        <span className="font-mono text-muted-foreground">
                          Due: {item.due_date}
                        </span>
                      </div>
                      <p className="text-foreground">{item.next_action}</p>
                    </div>

                    <div className="flex items-center gap-2">
                      <Select
                        value={item.owner_id ?? ""}
                        onValueChange={(ownerId) =>
                          ownerId &&
                          updateMutation.mutate({
                            id: item.id,
                            owner_id: ownerId,
                          })
                        }
                      >
                        <SelectTrigger className="h-7 w-40 text-xs">
                          <SelectValue placeholder="Reassign owner..." />
                        </SelectTrigger>
                        <SelectContent>
                          {staffList.map((u) => (
                            <SelectItem key={u.id} value={u.id}>
                              {u.full_name || u.email}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                      {item.status !== "completed" &&
                        item.status !== "cancelled" && (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            className="h-7 text-xs"
                            onClick={() =>
                              updateMutation.mutate({
                                id: item.id,
                                status: "completed",
                              })
                            }
                          >
                            Mark Done
                          </Button>
                        )}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        <TabsContent value="expiry-desk" className="pt-4 space-y-4">
          {expiryDesk && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {Object.entries(expiryDesk.counts_by_bucket).map(
                ([bucket, count]) => (
                  <Card key={bucket}>
                    <CardContent className="py-4">
                      <div className="text-xs uppercase font-bold text-muted-foreground">
                        {bucket.replace(/_/g, " ")}
                      </div>
                      <div className="text-2xl font-bold font-mono tabular-nums mt-1">
                        {count}
                      </div>
                    </CardContent>
                  </Card>
                ),
              )}
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  )
}
