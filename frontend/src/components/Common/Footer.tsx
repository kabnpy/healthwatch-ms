import { useAgencyBranding } from "@/hooks/useAgencyProfile"

export function Footer() {
  const currentYear = new Date().getFullYear()
  const { data: branding } = useAgencyBranding()
  const agencyName = branding?.agency_name || "Insurance Agency"

  return (
    <footer className="border-t py-4 px-6">
      <div className="flex flex-col items-center justify-between gap-2 sm:flex-row">
        <p className="text-muted-foreground text-xs">
          {agencyName} &bull; Agency Operations Workspace
        </p>
        <p className="text-muted-foreground text-xs tabular-nums">
          &copy; {currentYear} {agencyName}
        </p>
      </div>
    </footer>
  )
}
