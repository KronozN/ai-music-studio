import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import MusicLibraryPage from "./page";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { listRemovedTracks: vi.fn().mockResolvedValue([]), listTracks: vi.fn(), createTrack: vi.fn(), setTrackLength: vi.fn(), me: vi.fn().mockResolvedValue({ permissions: [] }) } };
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
    expect(screen.getByText("AI GENERATED · Acme · no audio")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Audio and rights" })).toHaveAttribute(
      "href",
      "/rights-management/t1",
    );
  });

  it("shows the API's message when the list cannot be loaded", async () => {
    vi.mocked(api.listTracks).mockRejectedValue(new ApiError("Service unavailable", 503));
    renderPage();
    expect(await screen.findByText("Service unavailable")).toBeInTheDocument();
  });

  it("offers the add-track form to someone who can edit", async () => {
    vi.mocked(api.listTracks).mockResolvedValue([]);
    vi.mocked(api.me).mockResolvedValue({ permissions: ["EDIT_CONTENT"] } as never);
    renderPage();

    expect(await screen.findByRole("form", { name: "Add track" })).toBeInTheDocument();
  });

  it("does not offer it to someone who can only read", async () => {
    vi.mocked(api.listTracks).mockResolvedValue([]);
    vi.mocked(api.me).mockResolvedValue({ permissions: ["READ"] } as never);
    renderPage();

    expect(await screen.findByText("Your role cannot add tracks.")).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Add track" })).not.toBeInTheDocument();
  });

  it("lets an editor add a missing length and correct a wrong one", async () => {
    const track = (seconds: number | null) =>
      [{ id: "t1", title: "Dawn", source_type: "LICENSED", effective_rights_status: "PENDING", duration_seconds: seconds }] as never;
    vi.mocked(api.listTracks).mockResolvedValue(track(null));
    vi.mocked(api.me).mockResolvedValue({ permissions: ["EDIT_CONTENT"] } as never);
    vi.mocked(api.setTrackLength).mockResolvedValue({} as never);
    const user = userEvent.setup();
    renderPage();

    const input = await screen.findByLabelText("Length of Dawn");
    await user.type(input, "3:75");
    await user.click(screen.getByRole("button", { name: "Save length" }));
    expect(screen.getByText(/Use minutes:seconds/)).toBeInTheDocument();
    expect(api.setTrackLength).not.toHaveBeenCalled();

    vi.mocked(api.listTracks).mockResolvedValue(track(225));
    await user.clear(input);
    await user.type(input, "3:45");
    await user.click(screen.getByRole("button", { name: "Save length" }));
    expect(await screen.findByText("3:45")).toBeInTheDocument();
    expect(api.setTrackLength).toHaveBeenCalledWith("t1", 225);

    await user.click(screen.getByRole("button", { name: "Edit length of Dawn" }));
    expect(screen.getByLabelText("Length of Dawn")).toHaveValue("3:45");
  });
});