import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api";
import { PlaylistForm } from "./playlist-form";
import { toPlaylistCreate } from "./schema";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: { createPlaylist: vi.fn(), listPlaylists: vi.fn().mockResolvedValue([]) },
  };
});
vi.mock("./schema", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./schema")>();
  return { ...actual, toPlaylistCreate: vi.fn(actual.toPlaylistCreate) };
});

beforeEach(() => {
  vi.clearAllMocks();
});

describe("PlaylistForm payload mapping", () => {
  it("says so, and sends nothing, when the payload cannot be built", async () => {
    vi.mocked(toPlaylistCreate).mockImplementationOnce(() => {
      throw new Error("mapping bug");
    });
    const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <PlaylistForm />
      </QueryClientProvider>,
    );
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Playlist name"), "Evening set");
    await user.click(screen.getByRole("button", { name: "Create playlist" }));

    expect(await screen.findByText("Could not prepare this playlist. Try again.")).toBeInTheDocument();
    expect(api.createPlaylist).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Create playlist" })).toBeEnabled();
  });
});