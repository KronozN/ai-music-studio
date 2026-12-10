import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api";
import { useApiHealth } from "./hooks";

vi.mock("@/lib/api", () => ({ api: { health: vi.fn() } }));

describe("useApiHealth", () => {
  beforeEach(() => vi.clearAllMocks());

  it("asks the API again on every mount, even when the app caches queries for a while", async () => {
    vi.mocked(api.health).mockResolvedValue({ status: "ok" });
    // The app-wide default keeps data fresh for a minute; a health check must not inherit that.
    const client = new QueryClient({ defaultOptions: { queries: { staleTime: 60_000 } } });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    );

    const first = renderHook(() => useApiHealth(), { wrapper });
    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    first.unmount();

    const second = renderHook(() => useApiHealth(), { wrapper });
    await waitFor(() => expect(api.health).toHaveBeenCalledTimes(2));
    second.unmount();
  });
});