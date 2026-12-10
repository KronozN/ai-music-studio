import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api, type TrackDetail } from "@/lib/api";
import { queryKeys } from "@/lib/query/keys";

import { useAddEvidence, useRevokeRights, useTrack, useTrackBusy, useUpdateLicence } from "./hooks";

vi.mock("@/lib/api", () => ({
  api: {
    getTrack: vi.fn(),
    listTracks: vi.fn(),
    updateLicence: vi.fn(),
    addEvidence: vi.fn(),
    revokeRights: vi.fn(),
  },
}));

const detail = { id: "t1", title: "Quiet morning", rights_status: "APPROVED" } as unknown as TrackDetail;
const licence = { basis: "OWNED", attribution_required: false, territory: "WORLDWIDE" } as const;

function setup() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
  return { queryClient, wrapper };
}

const evidenceInput = {
  applies_to: "BOTH",
  kind: "OTHER",
  description: "d",
  reference: "r",
} as const;

describe("track hooks", () => {
  beforeEach(() => vi.clearAllMocks());

  it("loads one track under its own key", async () => {
    vi.mocked(api.getTrack).mockResolvedValue(detail);
    const { wrapper, queryClient } = setup();

    const { result } = renderHook(() => useTrack("t1"), { wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));

    expect(api.getTrack).toHaveBeenCalledWith("t1");
    expect(queryClient.getQueryData(queryKeys.track("t1"))).toEqual(detail);
  });

  it("puts a saved licence straight into the cache and refreshes the list", async () => {
    const updated = { ...detail, rights_status: "PENDING_REVIEW" } as unknown as TrackDetail;
    vi.mocked(api.updateLicence).mockResolvedValue(updated);
    const { wrapper, queryClient } = setup();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    const { result } = renderHook(() => useUpdateLicence("t1"), { wrapper });
    await act(async () => {
      await result.current.mutateAsync({ scope: "RECORDING", payload: licence });
    });

    expect(api.updateLicence).toHaveBeenCalledWith("t1", "RECORDING", licence);
    expect(queryClient.getQueryData(queryKeys.track("t1"))).toEqual(updated);
    expect(invalidate).toHaveBeenCalledWith({ queryKey: queryKeys.tracks, exact: true });
  });

  it("sends evidence and revoke requests for the right track", async () => {
    vi.mocked(api.addEvidence).mockResolvedValue(detail);
    vi.mocked(api.revokeRights).mockResolvedValue(detail);
    const { wrapper } = setup();

    const { result } = renderHook(
      () => ({ add: useAddEvidence("t1"), revoke: useRevokeRights("t1") }),
      { wrapper },
    );
    const evidence = {
      applies_to: "BOTH",
      kind: "OTHER",
      description: "d",
      reference: "r",
    } as const;
    await act(async () => {
      await result.current.add.mutateAsync(evidence);
      await result.current.revoke.mutateAsync("Terms changed");
    });

    expect(api.addEvidence).toHaveBeenCalledWith("t1", evidence);
    expect(api.revokeRights).toHaveBeenCalledWith("t1", "Terms changed");
  });
    it("reports a track busy while any of its rights actions is running", async () => {
    let finish!: (value: TrackDetail) => void;
    vi.mocked(api.addEvidence).mockReturnValue(
      new Promise<TrackDetail>((resolve) => {
        finish = resolve;
      }),
    );
    const { wrapper } = setup();
    const { result } = renderHook(
      () => ({
        add: useAddEvidence("t1"),
        busy: useTrackBusy("t1"),
        otherBusy: useTrackBusy("t2"),
      }),
      { wrapper },
    );
    expect(result.current.busy).toBe(false);

    let pending: Promise<unknown> = Promise.resolve();
    act(() => {
      pending = result.current.add.mutateAsync(evidenceInput);
    });
    await waitFor(() => expect(result.current.busy).toBe(true));
    expect(result.current.otherBusy).toBe(false);

    await act(async () => {
      finish(detail);
      await pending;
    });
    await waitFor(() => expect(result.current.busy).toBe(false));
  });

  it("does not let an older refetch overwrite a newer mutation result", async () => {
    let resolveFetch!: (value: TrackDetail) => void;
    vi.mocked(api.getTrack).mockReturnValue(
      new Promise<TrackDetail>((resolve) => {
        resolveFetch = resolve;
      }),
    );
    const updated = { ...detail, rights_status: "REJECTED" } as unknown as TrackDetail;
    vi.mocked(api.revokeRights).mockResolvedValue(updated);
    const { wrapper, queryClient } = setup();

    renderHook(() => useTrack("t1"), { wrapper }); // starts a slow fetch
    const { result } = renderHook(() => useRevokeRights("t1"), { wrapper });
    await act(async () => {
      await result.current.mutateAsync("Terms changed");
    });

    // The older fetch finishes afterwards, with stale data.
    await act(async () => {
      resolveFetch(detail);
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    expect(queryClient.getQueryData(queryKeys.track("t1"))).toEqual(updated);

  });
});