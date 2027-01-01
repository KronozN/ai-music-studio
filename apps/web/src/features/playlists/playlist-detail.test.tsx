import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { PlaylistDetail } from "./playlist-detail";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
      getPlaylist: vi.fn(),
      listPlaylistTracks: vi.fn(),
      listTracks: vi.fn(),
      getReadiness: vi.fn(),
      listRenders: vi.fn(),
      listBackgrounds: vi.fn(),
      addPlaylistTrack: vi.fn(),
      removePlaylistTrack: vi.fn(),
      requestRender: vi.fn(),
      listJobs: vi.fn(),
      me: vi.fn(),
    },
  };
});

const track = {
  id: "t1",
  title: "Night Drive",
  rights_status: "APPROVED",
  effective_rights_status: "APPROVED",
};
const item = { position: 1, track };

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <PlaylistDetail playlistId="p1" />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

function serve(items: unknown[], ready = false) {
  vi.mocked(api.listPlaylistTracks).mockResolvedValue(items as never);
  vi.mocked(api.getReadiness).mockResolvedValue({
    playlist_id: "p1",
    ready,
    blockers: ready ? [] : [{ reason: "Playlist has no tracks." }],
  } as never);
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.getPlaylist).mockResolvedValue({
    id: "p1",
    name: "Autumn focus",
    genres: ["Lo-fi"],
    target_duration_minutes: 45,
  } as never);
  vi.mocked(api.listTracks).mockResolvedValue([track] as never);
  vi.mocked(api.listRenders).mockResolvedValue([]);
  vi.mocked(api.listBackgrounds).mockResolvedValue({ current: null, earlier: [] });
  vi.mocked(api.listJobs).mockResolvedValue([]);
  vi.mocked(api.me).mockResolvedValue({ permissions: ["READ", "REQUEST_RENDER"] } as never);
  serve([]);
});

describe("PlaylistDetail", () => {
  it("shows the playlist with its tracks, readiness, jobs and renders", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { name: "Autumn focus" })).toBeInTheDocument();
    for (const name of ["Tracks", "Jobs", "Render readiness", "Render requests"]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }
    expect(screen.getByText("Playlist has no tracks.")).toBeInTheDocument();
  });

  it("shows an added track and the new readiness without a reload", async () => {
    vi.mocked(api.addPlaylistTrack).mockResolvedValue([] as never);
    const user = renderPage();
    await user.selectOptions(await screen.findByLabelText("Track to add"), "t1");
    serve([item], true);
    await user.click(screen.getByRole("button", { name: "Add" }));

    expect(await screen.findByText("1. Night Drive")).toBeInTheDocument();
    expect(await screen.findByText(/every track is rights-approved/i)).toBeInTheDocument();
    expect(api.addPlaylistTrack).toHaveBeenCalledWith("p1", "t1");
    expect(screen.getByRole("button", { name: "Make preview video" })).toBeEnabled();
  });

  it("drops a removed track without a reload", async () => {
    serve([item], true);
    vi.mocked(api.removePlaylistTrack).mockResolvedValue([] as never);
    const user = renderPage();
    await screen.findByText("1. Night Drive");
    serve([]);
    await user.click(screen.getByRole("button", { name: "Remove" }));
    await waitFor(() => expect(screen.queryByText("1. Night Drive")).not.toBeInTheDocument());
  });

  it("shows the new tracks once an approved plan has been applied", async () => {
    const plan = (status: string) =>
      [{ id: "j1", kind: "PLAYLIST_PLAN", status, steps: [], stages: [], plan: null }] as never;
    vi.mocked(api.listJobs).mockResolvedValue(plan("APPROVED"));
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      renderPage();
      expect(await screen.findByText("No tracks yet.")).toBeInTheDocument();
      await screen.findByText("Approved, continuing");
      serve([item], true);
      vi.mocked(api.listJobs).mockResolvedValue(plan("COMPLETED"));
      await vi.advanceTimersByTimeAsync(2_100);
      expect(await screen.findByText("1. Night Drive")).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("lists the blockers when a render is refused", async () => {
    serve([item], true);
    vi.mocked(api.requestRender).mockRejectedValue(
      new ApiError("Playlist is not cleared for rendering.", 409, ["Licence expired."]),
    );
    const user = renderPage();
    await user.click(await screen.findByRole("button", { name: "Make preview video" }));
    expect(await screen.findByText("Licence expired.")).toBeInTheDocument();
  });

  it("shows the new job at once, and does not offer a second preview while it runs", async () => {
    serve([item], true);
    vi.mocked(api.requestRender).mockResolvedValue({} as never);
    const user = renderPage();
    const button = await screen.findByRole("button", { name: "Make preview video" });
    vi.mocked(api.listJobs).mockResolvedValue([
      { id: "j1", kind: "RENDER_PREVIEW", status: "PENDING", steps: [], stages: [] },
    ] as never);
    await user.click(button);
    expect(await screen.findByText("Waiting to start")).toBeInTheDocument();
    expect(api.requestRender).toHaveBeenCalledWith("p1", "PREVIEW");
    await waitFor(() => expect(button).toBeDisabled());
  });

  it("offers no preview to someone who may not request one", async () => {
    vi.mocked(api.me).mockResolvedValue({ permissions: ["READ"] } as never);
    serve([item], true);
    renderPage();
    await screen.findByText(/every track is rights-approved/i);
    expect(screen.queryByRole("button", { name: "Make preview video" })).not.toBeInTheDocument();
  });

  it("shows the API's message when the playlist cannot be loaded", async () => {
    vi.mocked(api.getPlaylist).mockRejectedValue(new ApiError("Playlist not found", 404));
    renderPage();
    expect(await screen.findByText("Playlist not found")).toBeInTheDocument();
  });
});
