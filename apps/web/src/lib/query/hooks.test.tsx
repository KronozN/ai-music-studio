import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { makeQueryClient } from "@/lib/query/client";
import { useApiHealth, useCreatePlaylist, usePlaylists } from "@/lib/query/hooks";
import { retryDelay, shouldRetry } from "@/lib/retry";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: { listPlaylists: vi.fn(), createPlaylist: vi.fn(), health: vi.fn() },
  };
});

const testClient = () =>
  new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });

function wrapperFor(client: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("usePlaylists", () => {
  it("returns the playlists from the API", async () => {
    vi.mocked(api.listPlaylists).mockResolvedValue([{ id: "p1", name: "Focus" }] as never);

    const { result } = renderHook(() => usePlaylists(), { wrapper: wrapperFor(testClient()) });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual([{ id: "p1", name: "Focus" }]);
  });

  it("exposes the ApiError when loading fails", async () => {
    vi.mocked(api.listPlaylists).mockRejectedValue(new ApiError("Boom", 500));

    const { result } = renderHook(() => usePlaylists(), { wrapper: wrapperFor(testClient()) });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error).toBeInstanceOf(ApiError);
    expect(result.current.error?.message).toBe("Boom");
  });
});

describe("useCreatePlaylist", () => {
  it("refreshes the playlist list after a successful create", async () => {
    vi.mocked(api.listPlaylists).mockResolvedValue([] as never);
    vi.mocked(api.createPlaylist).mockResolvedValue({ id: "p2" } as never);

    const { result } = renderHook(
      () => ({ list: usePlaylists(), create: useCreatePlaylist() }),
      { wrapper: wrapperFor(testClient()) },
    );
    await waitFor(() => expect(result.current.list.isSuccess).toBe(true));
    expect(api.listPlaylists).toHaveBeenCalledTimes(1);

    await act(async () => {
      await result.current.create.mutateAsync({
        name: "New",
        genres: ["Lo-fi"],
        target_duration_minutes: 45,
      });
    });

    await waitFor(() => expect(api.listPlaylists).toHaveBeenCalledTimes(2));
  });
});

describe("useApiHealth", () => {
  it("fails fast instead of retrying, even for an unreachable API", async () => {
    vi.mocked(api.health).mockRejectedValue(new ApiError("down", 0));
    const client = makeQueryClient();
    // If the hook ever retried, retries would be instant here and the call count would show it.
    client.setDefaultOptions({
      queries: { ...client.getDefaultOptions().queries, retryDelay: 0 },
    });

    const { result } = renderHook(() => useApiHealth(), { wrapper: wrapperFor(client) });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(api.health).toHaveBeenCalledTimes(1);
  });

  it("checks again each time the dashboard opens, inside the default cache window", async () => {
    vi.mocked(api.health).mockResolvedValue({ status: "ready" });
    const client = makeQueryClient();

    const first = renderHook(() => useApiHealth(), { wrapper: wrapperFor(client) });
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    first.unmount();

    const second = renderHook(() => useApiHealth(), { wrapper: wrapperFor(client) });
    await waitFor(() => expect(api.health).toHaveBeenCalledTimes(2));
    second.unmount();
  });
});

describe("makeQueryClient", () => {
  it("never retries mutations, because creates are not idempotent yet", () => {
    expect(makeQueryClient().getDefaultOptions().mutations?.retry).toBe(false);
  });

  it("retries queries only through the shared retry policy", () => {
    const queries = makeQueryClient().getDefaultOptions().queries;
    expect(queries?.retry).toBe(shouldRetry);
    expect(queries?.retryDelay).toBe(retryDelay);
  });
});