import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api";
import { retryDelay, shouldRetry } from "@/lib/retry";

const fail = (status: number, retryAfterMs?: number) =>
  new ApiError("failed", status, [], retryAfterMs);

describe("shouldRetry", () => {
  it.each([0, 429, 500, 502, 503, 504])("retries a %i up to twice", (status) => {
    expect(shouldRetry(0, fail(status))).toBe(true);
    expect(shouldRetry(1, fail(status))).toBe(true);
    expect(shouldRetry(2, fail(status))).toBe(false);
  });

  it.each([400, 401, 403, 404, 409, 422])("never retries a %i", (status) => {
    expect(shouldRetry(0, fail(status))).toBe(false);
  });

  it("does not retry errors that are not ApiError", () => {
    expect(shouldRetry(0, new Error("boom"))).toBe(false);
  });
});

describe("retryDelay", () => {
  it("doubles each attempt with jitter inside plus or minus 20 percent", () => {
    for (const [attempt, base] of [[0, 500], [1, 1000], [2, 2000]] as const) {
      for (let i = 0; i < 50; i++) {
        const delay = retryDelay(attempt, fail(500));
        expect(delay).toBeGreaterThanOrEqual(base * 0.8);
        expect(delay).toBeLessThanOrEqual(base * 1.2);
      }
    }
  });

  it("never exceeds 8 seconds without a server hint", () => {
    expect(retryDelay(20, fail(500))).toBeLessThanOrEqual(8000);
  });

  it("waits at least as long as the server asks, up to 30 seconds", () => {
    expect(retryDelay(0, fail(429, 5000))).toBe(5000);
    expect(retryDelay(0, fail(429, 120_000))).toBe(30_000);
  });

  it("never retries sooner than its own backoff, even if the server says 0", () => {
    const delay = retryDelay(0, fail(429, 0));
    expect(delay).toBeGreaterThanOrEqual(400);
    expect(delay).toBeLessThanOrEqual(600);
  });
});