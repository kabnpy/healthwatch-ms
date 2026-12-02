import {
  type ClientCreate,
  type ClientPublic,
  type ClientStatement,
  type ClientsPublic,
  ClientsService,
  type ClientUpdate,
  type DocumentPublic,
  type DocumentsPublic,
  DocumentsService,
  FinancialsService,
  type InvoicePublic,
  type InvoicesPublic,
  type PaymentRecordCreate,
  type PaymentRecordPublic,
  type PaymentRecordsPublic,
  PaymentRecordsService,
  type PoliciesPublic,
  PoliciesService,
  type PolicyPublic,
  type PolicyUpdate,
  type policiesCreatePolicyData,
  type RenewalPublic,
  type RenewalsPublic,
  RenewalsService,
  StatementsService,
} from "@/client"

export interface ListParams {
  skip?: number
  limit?: number
}

export interface PolicyListParams extends ListParams {
  clientId?: string
  status?: string
}

export interface DocumentListParams extends ListParams {
  entityType?: string
  entityId?: string
}

export interface LedgerListParams extends ListParams {
  clientId?: string
}

export interface ClientDataTransport {
  clients: {
    list: (params?: ListParams) => Promise<ClientsPublic>
    get: (id: string) => Promise<ClientPublic>
    create: (body: ClientCreate) => Promise<ClientPublic>
    update: (id: string, body: ClientUpdate) => Promise<ClientPublic>
  }
  policies: {
    list: (params?: PolicyListParams) => Promise<PoliciesPublic>
    get: (id: string) => Promise<PolicyPublic>
    create: (body: policiesCreatePolicyData["body"]) => Promise<PolicyPublic>
    update: (id: string, body: PolicyUpdate) => Promise<PolicyPublic>
  }
  renewals: {
    list: (params?: ListParams) => Promise<RenewalsPublic>
    get: (id: string) => Promise<RenewalPublic>
  }
  documents: {
    list: (params?: DocumentListParams) => Promise<DocumentsPublic>
  }
  ledger: {
    listInvoices: (params?: LedgerListParams) => Promise<InvoicesPublic>
    listPayments: (params?: LedgerListParams) => Promise<PaymentRecordsPublic>
    getStatement: (clientId: string) => Promise<ClientStatement>
    createPayment: (body: PaymentRecordCreate) => Promise<PaymentRecordPublic>
  }
}

function unwrap<T>(promise: Promise<{ data: T }>): Promise<T> {
  return promise.then((res) => res.data)
}

export function createHttpClientTransport(): ClientDataTransport {
  return {
    clients: {
      list: (params) =>
        unwrap(
          ClientsService.readClients({
            query: { skip: params?.skip, limit: params?.limit },
            throwOnError: true,
          }) as Promise<{ data: ClientsPublic }>,
        ),
      get: (id) =>
        unwrap(
          ClientsService.readClient({
            path: { id },
            throwOnError: true,
          }) as Promise<{ data: ClientPublic }>,
        ),
      create: (body) =>
        unwrap(
          ClientsService.createClient({
            body,
            throwOnError: true,
          }) as Promise<{ data: ClientPublic }>,
        ),
      update: (id, body) =>
        unwrap(
          ClientsService.updateClient({
            path: { id },
            body,
            throwOnError: true,
          }) as Promise<{ data: ClientPublic }>,
        ),
    },
    policies: {
      list: (params) =>
        unwrap(
          PoliciesService.readPolicies({
            query: {
              skip: params?.skip,
              limit: params?.limit,
              client_id: params?.clientId,
            },
            throwOnError: true,
          }) as Promise<{ data: PoliciesPublic }>,
        ),
      get: (id) =>
        unwrap(
          PoliciesService.readPolicy({
            path: { id },
            throwOnError: true,
          }) as Promise<{ data: PolicyPublic }>,
        ),
      create: (body) =>
        unwrap(
          PoliciesService.createPolicy({
            body,
            throwOnError: true,
          }) as Promise<{ data: PolicyPublic }>,
        ),
      update: (id, body) =>
        unwrap(
          PoliciesService.updatePolicy({
            path: { id },
            body,
            throwOnError: true,
          }) as Promise<{ data: PolicyPublic }>,
        ),
    },
    renewals: {
      list: (params) =>
        unwrap(
          RenewalsService.readRenewals({
            query: { skip: params?.skip, limit: params?.limit },
            throwOnError: true,
          }) as Promise<{ data: RenewalsPublic }>,
        ),
      get: (id) =>
        unwrap(
          RenewalsService.readRenewal({
            path: { id },
            throwOnError: true,
          }) as Promise<{ data: RenewalPublic }>,
        ),
    },
    documents: {
      list: (params) =>
        unwrap(
          DocumentsService.readDocuments({
            query: {
              skip: params?.skip,
              limit: params?.limit,
              entity_type: params?.entityType,
              entity_id: params?.entityId,
            },
            throwOnError: true,
          }) as Promise<{ data: DocumentsPublic }>,
        ),
    },
    ledger: {
      listInvoices: (params) =>
        unwrap(
          FinancialsService.readInvoices({
            query: {
              skip: params?.skip,
              limit: params?.limit,
              client_id: params?.clientId,
            },
            throwOnError: true,
          }) as Promise<{ data: InvoicesPublic }>,
        ),
      listPayments: (params) =>
        unwrap(
          PaymentRecordsService.recordsReadPaymentRecords({
            query: {
              skip: params?.skip,
              limit: params?.limit,
              client_id: params?.clientId,
            },
            throwOnError: true,
          }) as Promise<{ data: PaymentRecordsPublic }>,
        ),
      getStatement: (clientId) =>
        unwrap(
          StatementsService.getClientStatement({
            path: { client_id: clientId },
            throwOnError: true,
          }) as Promise<{ data: ClientStatement }>,
        ),
      createPayment: (body) =>
        unwrap(
          PaymentRecordsService.recordsCreatePaymentRecord({
            body,
            throwOnError: true,
          }) as Promise<{ data: PaymentRecordPublic }>,
        ),
    },
  }
}

export interface InMemorySeed {
  clients?: ClientPublic[]
  policies?: PolicyPublic[]
  renewals?: RenewalPublic[]
  documents?: DocumentPublic[]
  invoices?: InvoicePublic[]
  payments?: PaymentRecordPublic[]
  statements?: Record<string, ClientStatement>
}

export function createInMemoryClientTransport(
  seed: InMemorySeed = {},
): ClientDataTransport {
  const clients = [...(seed.clients ?? [])]
  const policies = [...(seed.policies ?? [])]
  const renewals = [...(seed.renewals ?? [])]
  const documents = [...(seed.documents ?? [])]
  const invoices = [...(seed.invoices ?? [])]
  const payments = [...(seed.payments ?? [])]
  const statements = { ...(seed.statements ?? {}) }

  let seq = 1
  const nextId = () => `mem-${seq++}`

  const paginate = <T>(items: T[], params?: ListParams) => {
    const skip = params?.skip ?? 0
    const limit = params?.limit ?? 100
    return {
      data: items.slice(skip, skip + limit),
      count: items.length,
    }
  }

  const withActivePolicyCount = (client: ClientPublic): ClientPublic => ({
    ...client,
    active_policy_count: policies.filter(
      (p) => p.client_id === client.id && p.status === "Active",
    ).length,
  })

  return {
    clients: {
      list: async (params) => {
        const paged = paginate(clients.map(withActivePolicyCount), params)
        return paged
      },
      get: async (id) => {
        const found = clients.find((c) => c.id === id)
        if (!found) {
          throw { status: 404, detail: "Client not found" }
        }
        return withActivePolicyCount(found)
      },
      create: async (body) => {
        const created: ClientPublic = {
          id: nextId(),
          active_policy_count: 0,
          ...body,
        }
        clients.push(created)
        return created
      },
      update: async (id, body) => {
        const idx = clients.findIndex((c) => c.id === id)
        if (idx === -1) {
          throw { status: 404, detail: "Client not found" }
        }
        clients[idx] = { ...clients[idx], ...body } as ClientPublic
        return withActivePolicyCount(clients[idx])
      },
    },
    policies: {
      list: async (params) => {
        let filtered = policies
        if (params?.clientId) {
          filtered = filtered.filter((p) => p.client_id === params.clientId)
        }
        if (params?.status) {
          filtered = filtered.filter((p) => p.status === params.status)
        }
        return paginate(filtered, params)
      },
      get: async (id) => {
        const found = policies.find((p) => p.id === id)
        if (!found) {
          throw { status: 404, detail: "Policy not found" }
        }
        return found
      },
      create: async (body) => {
        const created = {
          id: nextId(),
          status: "Active",
          ...body,
        } as unknown as PolicyPublic
        policies.push(created)
        return created
      },
      update: async (id, body) => {
        const idx = policies.findIndex((p) => p.id === id)
        if (idx === -1) {
          throw { status: 404, detail: "Policy not found" }
        }
        const current = policies[idx] as Record<string, unknown>
        const incoming = body as Record<string, unknown>
        if (
          typeof incoming.version === "number" &&
          typeof current.version === "number" &&
          incoming.version !== current.version
        ) {
          throw {
            status: 409,
            detail: "Optimistic concurrency conflict: policy version mismatch",
          }
        }
        policies[idx] = {
          ...policies[idx],
          ...body,
          ...(typeof current.version === "number"
            ? { version: current.version + 1 }
            : {}),
        } as PolicyPublic
        return policies[idx]
      },
    },
    renewals: {
      list: async (params) => paginate(renewals, params),
      get: async (id) => {
        const found = renewals.find((r) => r.id === id)
        if (!found) {
          throw { status: 404, detail: "Renewal not found" }
        }
        return found
      },
    },
    documents: {
      list: async (params) => {
        let filtered = documents
        if (params?.entityType) {
          filtered = filtered.filter((d) => d.entity_type === params.entityType)
        }
        if (params?.entityId) {
          filtered = filtered.filter((d) => d.entity_id === params.entityId)
        }
        return paginate(filtered, params)
      },
    },
    ledger: {
      listInvoices: async (params) => {
        const filtered = params?.clientId
          ? invoices.filter((i) => i.client_id === params.clientId)
          : invoices
        return paginate(filtered, params)
      },
      listPayments: async (params) => {
        const filtered = params?.clientId
          ? payments.filter((p) => p.client_id === params.clientId)
          : payments
        return paginate(filtered, params)
      },
      getStatement: async (clientId) => {
        const found = statements[clientId]
        if (!found) {
          throw { status: 404, detail: "Statement not found" }
        }
        return found
      },
      createPayment: async (body) => {
        const created = {
          id: nextId(),
          ...body,
        } as unknown as PaymentRecordPublic
        payments.push(created)
        return created
      },
    },
  }
}
