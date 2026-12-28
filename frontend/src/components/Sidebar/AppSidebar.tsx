import {
  BarChart3,
  ClipboardList,
  CreditCard,
  FileSpreadsheet,
  LayoutDashboard,
  Library,
  RefreshCw,
  ShieldAlert,
  UserCheck,
  UserRound,
} from "lucide-react"

import { SidebarAppearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
} from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import { can } from "@/lib/rbac"
import { type Item, Main } from "./Main"
import { User } from "./User"

const baseItems: Item[] = [
  { icon: LayoutDashboard, title: "Dashboard", path: "/" },
  { icon: ClipboardList, title: "Work Queue", path: "/work-queue" },
  { icon: UserRound, title: "Clients", path: "/clients" },
  { icon: FileSpreadsheet, title: "Quotations", path: "/quotations" },
  { icon: RefreshCw, title: "Renewals", path: "/renewals" },
  { icon: ShieldAlert, title: "Claims", path: "/claims" },
  { icon: CreditCard, title: "Financials", path: "/financials" },
  { icon: BarChart3, title: "Reports", path: "/reports" },
]

export function AppSidebar() {
  const { user: currentUser } = useAuth()

  const items: Item[] = [
    ...baseItems,
    ...(can(currentUser, "staff")
      ? [{ icon: Library, title: "Catalog", path: "/catalog/products" }]
      : []),
    ...(can(currentUser, "admin")
      ? [{ icon: UserCheck, title: "Admin", path: "/admin" }]
      : []),
  ]

  return (
    <Sidebar variant="inset" collapsible="icon">
      <SidebarHeader className="px-4 py-2 pb-3 mb-1 group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:items-center">
        <Logo variant="responsive" />
      </SidebarHeader>
      <SidebarContent className="pt-2">
        <Main items={items} />
      </SidebarContent>
      <SidebarFooter>
        <SidebarAppearance />
        <User user={currentUser} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
