import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { makeQueryClient } from "@/lib/query/client";
import PlaylistsPage from "./page";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: { listPlaylists: vi.fn(), createPlaylist: vi.fn() },
  };
});

const playlist = {
  id: "p1",
  name: "Focus",
  description: null,
  genres: ["Lo-fi", "Ambient"],
  target_duration_minutes: 45,
  mood: null,
  status: "DRAFT",
  created_at: "2026-11-29T00:00:00Z",
};

function renderPage() {
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <PlaylistsPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("PlaylistsPage list", () => {
  it("shows Loading until the list arrives", () => {
    vi.mocked(api.listPlaylists).mockReturnValue(new Promise(() => undefined) as never);
    renderPage();
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("lists each playlist as a link to its page", async () => {
    vi.mocked(api.listPlaylists).mockResolvedValue([playlist] as never);
    renderPage();
    const link = await screen.findByRole("link", { name: "Focus" });
    expect(link).toHaveAttribute("href", "/playlists/p1");
    expect(screen.getByText("Lo-fi · Ambient · 45 min")).toBeInTheDocument();
  });

  it("says when there are no playlists yet", async () => {
    vi.mocked(api.listPlaylists).mockResolvedValue([] as never);
    renderPage();
    expect(await screen.findByText("No playlists yet.")).toBeInTheDocument();
  });

  it("shows the error instead of loading forever, and does not retry a 401", async () => {
    vi.mocked(api.listPlaylists).mockRejectedValue(new ApiError("Invalid or expired token.", 401));
    renderPage();
    expect(await screen.findByText("Invalid or expired token.")).toBeInTheDocument();
    expect(screen.queryByText("Loading…")).not.toBeInTheDocument();
    expect(api.listPlaylists).toHaveBeenCalledTimes(1);
  });
});