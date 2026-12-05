import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import MusicLibraryPage from "./page";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { listTracks: vi.fn(), createTrack: vi.fn() } };
});

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <MusicLibraryPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("MusicLibraryPage", () => {
  it("says so when there are no tracks", async () => {
    vi.mocked(api.listTracks).mockResolvedValue([]);
    renderPage();
    expect(await screen.findByText("No tracks yet.")).toBeInTheDocument();
  });

  it("lists tracks with their status and a link to their rights", async () => {
    vi.mocked(api.listTracks).mockResolvedValue([
      {
        id: "t1",
        title: "Night Drive",
        source_type: "AI_GENERATED",
        artist_or_provider: "Acme",
        effective_rights_status: "PENDING",
      },
    ] as never);
    renderPage();

    expect(await screen.findByText("Night Drive")).toBeInTheDocument();
    expect(screen.getByText("AI GENERATED · Acme")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Rights" })).toHaveAttribute(
      "href",
      "/rights-management/t1",
    );
  });

  it("shows the API's message when the list cannot be loaded", async () => {
    vi.mocked(api.listTracks).mockRejectedValue(new ApiError("Service unavailable", 503));
    renderPage();
    expect(await screen.findByText("Service unavailable")).toBeInTheDocument();
  });
});