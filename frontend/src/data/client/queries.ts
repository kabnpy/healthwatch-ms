import { queryOptions } from "@tanstack/react-query"
import {
  type ClientDataTransport,
  createHttpClientTransport,
  type DocumentListParams,
  type LedgerListParams,
  type ListParams,
  type PolicyListParams,
} from "./transport"

export const clientDataKeys = {
  clients: {
    all: ["clients"] as const,
    list: (params?: ListParams) => ["clients", "list", params ?? {}] as const,
    detail: (id: string) => ["clients", "detail", id] as const,
  },
  policies: {
    all: ["policies"] as const,
    list: (params?: PolicyListParams) =>
      ["policies", "list", params ?? {}] as const,
    detail: (id: string) => ["policies", "detail", id] as const,
  },
  renewals: {
    all: ["renewals"] as const,
    list: (params?: ListParams) => ["renewals", "list", params ?? {}] as const,
    detail: (id: string) => ["renewals", "detail", id] as const,
  },
  documents: {
    all: ["documents"] as const,
    list: (params?: DocumentListParams) =>
      ["documents", "list", params ?? {}] as const,
  },
  ledger: {
    all: ["ledger"] as const,
    invoices: (params?: LedgerListParams) =>
      ["ledger", "invoices", params ?? {}] as const,
    payments: (params?: LedgerListParams) =>
      ["ledger", "payments", params ?? {}] as const,
  },
  statements: {
    all: ["statements"] as const,
    detail: (clientId: string) => ["statements", "detail", clientId] as const,
  },
}

const defaultHttpTransport = createHttpClientTransport()

export function createClientDataQueries(
  transport: ClientDataTransport = defaultHttpTransport,
) {
  return {
    clients: {
      list: (params?: ListParams) =>
        queryOptions({
          queryKey: clientDataKeys.clients.list(params),
          queryFn: () => transport.clients.list(params),
        }),
      detail: (id: string) =>
        queryOptions({
          queryKey: clientDataKeys.clients.detail(id),
          queryFn: () => transport.clients.get(id),
        }),
    },
    policies: {
      list: (params?: PolicyListParams) =>
        queryOptions({
          queryKey: clientDataKeys.policies.list(params),
          queryFn: () => transport.policies.list(params),
        }),
      detail: (id: string) =>
        queryOptions({
          queryKey: clientDataKeys.policies.detail(id),
          queryFn: () => transport.policies.get(id),
        }),
    },
    renewals: {
      list: (params?: ListParams) =>
        queryOptions({
          queryKey: clientDataKeys.renewals.list(params),
          queryFn: () => transport.renewals.list(params),
        }),
      detail: (id: string) =>
        queryOptions({
          queryKey: clientDataKeys.renewals.detail(id),
          queryFn: () => transport.renewals.get(id),
        }),
    },
    documents: {
      list: (params?: DocumentListParams) =>
        queryOptions({
          queryKey: clientDataKeys.documents.list(params),
          queryFn: () => transport.documents.list(params),
        }),
    },
    ledger: {
      invoices: (params?: LedgerListParams) =>
        queryOptions({
          queryKey: clientDataKeys.ledger.invoices(params),
          queryFn: () => transport.ledger.listInvoices(params),
        }),
      payments: (params?: LedgerListParams) =>
        queryOptions({
          queryKey: clientDataKeys.ledger.payments(params),
          queryFn: () => transport.ledger.listPayments(params),
        }),
      statement: (clientId: string) =>
        queryOptions({
          queryKey: clientDataKeys.statements.detail(clientId),
          queryFn: () => transport.ledger.getStatement(clientId),
        }),
    },
  }
}

export const clientDataQueries = createClientDataQueries()
