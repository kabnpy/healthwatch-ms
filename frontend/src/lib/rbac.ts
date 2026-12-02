import type { UserPublic, UserRole } from "@/client"

export type Capability = "admin" | "agent" | "finance" | "staff"

const ROLE_CAPABILITIES: Record<UserRole, ReadonlySet<Capability>> = {
  Admin: new Set<Capability>(["admin", "agent", "finance", "staff"]),
  Agent: new Set<Capability>(["agent", "staff"]),
  Finance: new Set<Capability>(["finance", "staff"]),
  Viewer: new Set<Capability>(["staff"]),
}

/**
 * Returns true if the given user holds the requested RBAC capability.
 */
export function can(
  user: Pick<UserPublic, "role" | "is_superuser"> | null | undefined,
  capability: Capability,
): boolean {
  if (!user) return false
  if (user.is_superuser) return true
  const role = user.role ?? "Viewer"
  return ROLE_CAPABILITIES[role]?.has(capability) ?? false
}
