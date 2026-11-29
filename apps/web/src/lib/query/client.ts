import { QueryClient } from "@tanstack/react-query";
import { retryDelay, shouldRetry } from "@/lib/retry";

export function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: 30_000, retry: shouldRetry, retryDelay },
      // A retried create could duplicate data until the API has idempotency keys.
      mutations: { retry: false },
    },
  });
}

let browserQueryClient: QueryClient | undefined;

export function getQueryClient(): QueryClient {
  // Never share a client between server renders. In the browser, reuse one.
  if (typeof window === "undefined") return makeQueryClient();
  browserQueryClient ??= makeQueryClient();
  return browserQueryClient;
}