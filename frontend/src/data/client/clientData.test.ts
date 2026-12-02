import { QueryClient } from "@tanstack/react-query"
import { describe, expect, it } from "vitest"
import type { ClientPublic, PolicyPublic } from "@/client"
import {
  CROSS_DOMAIN_INVALIDATION_MAP,
  createClientDataQueries,
  createInMemoryClientTransport,
  invalidateDomain,
  parseApiError,
} from "./index"

describe("Client Data Seam", () => {
  it("fetches clients with active_policy_count and policies via real QueryClient", async () => {
    const client1: ClientPublic = {
      id: "c-1",
      name: "Acme Ltd",
      kra_pin: "P000111222A",
      email: "acme@example.com",
      phone: "+254700000001",
      active_policy_count: 0,
    }
    const policy1 = {
      id: "p-1",
      policy_number: "POL-001",
      client_id: "c-1",
      product_id: "prod-1",
      status: "Active",
      inception_date: "2026-01-01",
      expiry_date: "2026-12-31",
    } as unknown as PolicyPublic

    const transport = createInMemoryClientTransport({
      clients: [client1],
      policies: [policy1],
    })
    const queries = createClientDataQueries(transport)
    const queryClient = new QueryClient()

    const clientsRes = await queryClient.fetchQuery(queries.clients.list())
    expect(clientsRes.count).toBe(1)
    expect(clientsRes.data[0].active_policy_count).toBe(1)

    const policiesRes = await queryClient.fetchQuery(
      queries.policies.list({ clientId: "c-1" }),
    )
    expect(policiesRes.count).toBe(1)
    expect(policiesRes.data[0].policy_number).toBe("POL-001")
  })

  it("invalidates dependent domains according to CROSS_DOMAIN_INVALIDATION_MAP", async () => {
    const transport = createInMemoryClientTransport({
      clients: [
        {
          id: "c-1",
          name: "Acme Ltd",
          kra_pin: "P000111222A",
          email: "acme@example.com",
          phone: "+254700000001",
          active_policy_count: 0,
        },
      ],
    })
    const queries = createClientDataQueries(transport)
    const queryClient = new QueryClient()

    // Prime cache
    await queryClient.fetchQuery(queries.clients.list())
    await queryClient.fetchQuery(queries.policies.list())
    await queryClient.fetchQuery(queries.renewals.list())

    expect(
      queryClient.getQueryState(queries.clients.list().queryKey)?.isInvalidated,
    ).toBe(false)
    expect(
      queryClient.getQueryState(queries.policies.list().queryKey)
        ?.isInvalidated,
    ).toBe(false)
    expect(
      queryClient.getQueryState(queries.renewals.list().queryKey)
        ?.isInvalidated,
    ).toBe(false)

    expect(CROSS_DOMAIN_INVALIDATION_MAP.policy).toEqual([
      "policies",
      "clients",
      "renewals",
      "statements",
    ])

    await invalidateDomain(queryClient, "policy")

    expect(
      queryClient.getQueryState(queries.clients.list().queryKey)?.isInvalidated,
    ).toBe(true)
    expect(
      queryClient.getQueryState(queries.policies.list().queryKey)
        ?.isInvalidated,
    ).toBe(true)
    expect(
      queryClient.getQueryState(queries.renewals.list().queryKey)
        ?.isInvalidated,
    ).toBe(true)
  })

  it("surfaces 409 OCC conflicts from in-memory adapter through parseApiError", async () => {
    const policy1 = {
      id: "p-1",
      policy_number: "POL-001",
      client_id: "c-1",
      product_id: "prod-1",
      status: "Active",
      inception_date: "2026-01-01",
      expiry_date: "2026-12-31",
      version: 2,
    } as unknown as PolicyPublic

    const transport = createInMemoryClientTransport({ policies: [policy1] })

    await expect(
      transport.policies.update("p-1", { version: 1 } as never),
    ).rejects.toMatchObject({ status: 409 })

    try {
      await transport.policies.update("p-1", { version: 1 } as never)
    } catch (err) {
      const normalized = parseApiError(err)
      expect(normalized.isConflict).toBe(true)
      expect(normalized.code).toBe("CONFLICT")
      expect(normalized.status).toBe(409)
    }
  })
})
