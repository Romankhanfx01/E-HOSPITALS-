import { QueryClient } from "@tanstack/react-query";

export const queryKeys = {
  me: ["auth", "me"] as const,
  dashboard: ["dashboard"] as const,
  medicines: {
    all: ["medicines"] as const,
    list: (query: string) => ["medicines", "list", query] as const,
  },
  patients: {
    all: ["patients"] as const,
    search: (query: string) => ["patients", "search", query] as const,
    detail: (patientId: string) => ["patients", "detail", patientId] as const,
    timeline: (patientId: string) => ["patients", "timeline", patientId] as const,
  },
  pharmacy: {
    all: ["pharmacy"] as const,
    stock: ["pharmacy", "stock"] as const,
    dispensingQueue: ["pharmacy", "dispensing-queue"] as const,
    sales: ["pharmacy", "sales"] as const,
    returns: ["pharmacy", "returns"] as const,
    controlled: ["pharmacy", "controlled-drug-register"] as const,
  },
};

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: 30_000, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  });
}
