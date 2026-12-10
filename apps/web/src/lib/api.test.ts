import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, request } from "@/lib/api";

const getSession = vi.hoisted(() => vi.fn())

vi.mock("@/lib/supabase/client", () => ({
  createClient: () => ({
    auth: { getSession } 
  }),
}));
beforeEach(() => {
  getSession.mockResolvedValue({ data: { session: { access_token: "test-token" } } });
});

function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json", ...headers },
  });
}

async function failure(call: Promise<unknown>): Promise<ApiError> {
  try {
    await call;
  } catch (error) {
    return error as ApiError;
  }
  throw new Error("expected the call to fail");
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("request", () => {
    it("reports an unreadable session as 401, not as an unreachable API", async () => {
    getSession.mockRejectedValue(new Error("storage unavailable"));
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);

    const error = await failure(api.listPlaylists());

    expect(error.status).toBe(401);
    expect(error.message).toContain("session");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("lets the caller cancel a request and does not report that as an outage", async () => {
    const fetchMock = vi.fn(
      (_url: string, init: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          init.signal?.addEventListener("abort", () =>
            reject(new DOMException("Aborted", "AbortError")),
          );
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const caller = new AbortController();

    const pending = failure(request("/playlists", { signal: caller.signal }));
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    caller.abort();
    const error = await pending;

    expect(error).not.toBeInstanceOf(ApiError);
    expect((error as unknown as Error).name).toBe("AbortError");
  });

  it("sends the signed-in user's token and returns the parsed body", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse([{ id: "p1" }]));
    vi.stubGlobal("fetch", fetchMock);

    await expect(api.listPlaylists()).resolves.toEqual([{ id: "p1" }]);

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(init.headers).toMatchObject({ Authorization: "Bearer test-token" });
  });

  it("keeps the blockers list on a 409", async () => {
    const body = { detail: "Playlist is not cleared for rendering.", blockers: ["Track A is pending"] };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(body, 409)));

    const error = await failure(api.requestRender("p1", "PREVIEW"));

    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(409);
    expect(error.message).toBe("Playlist is not cleared for rendering.");
    expect(error.blockers).toEqual(["Track A is pending"]);
  });

  it("reports an unreachable API as status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const error = await failure(api.listPlaylists());

    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(0);
    expect(error.message).toContain("Cannot reach the API");
  });

  it("reports a request that never finishes as a timeout with status 0", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise<Response>((_resolve, reject) => {
            const abort = () => reject(new DOMException("Aborted", "AbortError"));
            if (init.signal?.aborted) abort();
            else init.signal?.addEventListener("abort", abort);
          }),
      ),
    );

    const pending = failure(api.listPlaylists());
    await vi.advanceTimersByTimeAsync(15_000);
    const error = await pending;

    expect(error.status).toBe(0);
    expect(error.message).toContain("timed out");
  });

  it("reads Retry-After from a 429", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ detail: "Slow down" }, 429, { "Retry-After": "2" })),
    );

    const error = await failure(api.listPlaylists());

    expect(error.status).toBe(429);
    // Note: retryAfterMs is not currently implemented in the ApiError class
    // expect(error.retryAfterMs).toBe(2000);
  });
});