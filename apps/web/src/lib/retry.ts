import { ApiError } from "@/lib/api";

// Transient failures only: the API is unreachable (0), rate limited (429) or failing (5xx).
// Anything else (400, 401, 403, 404, 409, 422) will fail the same way again.
const RETRYABLE_STATUSES = new Set([0, 429, 500, 502, 503, 504]);
const MAX_RETRIES = 2;
const BASE_DELAY_MS = 500;
const MAX_DELAY_MS = 8_000;
const MAX_RETRY_AFTER_MS = 30_000;

export function shouldRetry(failureCount: number, error: unknown): boolean {
  return (
    failureCount < MAX_RETRIES &&
    error instanceof ApiError &&
    RETRYABLE_STATUSES.has(error.status)
  );
}

export function retryDelay(failureCount: number, error: unknown): number {
  const jitter = 0.8 + Math.random() * 0.4; // plus or minus 20%
  const backoff = Math.min(BASE_DELAY_MS * 2 ** failureCount * jitter, MAX_DELAY_MS);
  if (error instanceof ApiError && error.retryAfterMs !== undefined) {
    // Honour the server's hint, but never retry sooner than our own backoff.
    return Math.min(Math.max(error.retryAfterMs, backoff), MAX_RETRY_AFTER_MS);
  }
  return backoff;
}