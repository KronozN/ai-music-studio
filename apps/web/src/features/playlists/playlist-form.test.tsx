import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { PlaylistForm } from "../playlists/playlist-form";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: { createPlaylist: vi.fn(), listPlaylists: vi.fn().mockResolvedValue([]) },
  };
});

function renderForm() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <PlaylistForm />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

const submitButton = () => screen.getByRole("button", { name: /create playlist|saving/i });

beforeEach(() => {
  vi.clearAllMocks();
});

describe("PlaylistForm", () => {
  it("shows a message for invalid input and does not call the API", async () => {
    const user = renderForm();
    await user.type(screen.getByLabelText("Playlist name"), "x");
    await user.click(submitButton());

    expect(await screen.findByText("Enter a name of at least 2 characters.")).toBeInTheDocument();
    expect(api.createPlaylist).not.toHaveBeenCalled();
  });

  it("sends the payload once and clears the name on success", async () => {
    vi.mocked(api.createPlaylist).mockResolvedValue({ id: "p1" } as never);
    const user = renderForm();
    await user.type(screen.getByLabelText("Playlist name"), "Autumn focus");
    await user.click(submitButton());

    await waitFor(() => expect(api.createPlaylist).toHaveBeenCalledTimes(1));
    expect(api.createPlaylist).toHaveBeenCalledWith({
      name: "Autumn focus",
      genres: ["Lo-fi", "Ambient"],
      target_duration_minutes: 45,
    });
    await waitFor(() => expect(screen.getByLabelText("Playlist name")).toHaveValue(""));
  });

  it("creates only one playlist when the button is clicked twice quickly", async () => {
    let finish!: (value: unknown) => void;
    vi.mocked(api.createPlaylist).mockReturnValue(
      new Promise((resolve) => {
        finish = resolve;
      }) as never,
    );
    const user = renderForm();
    await user.type(screen.getByLabelText("Playlist name"), "Autumn focus");

    await user.dblClick(submitButton());
    await waitFor(() => expect(api.createPlaylist).toHaveBeenCalledTimes(1));
    finish({ id: "p1" });

    await waitFor(() => expect(submitButton()).toBeEnabled());
    expect(api.createPlaylist).toHaveBeenCalledTimes(1);
  });

  it("disables the button and says Saving while the request runs", async () => {
    vi.mocked(api.createPlaylist).mockReturnValue(new Promise(() => undefined) as never);
    const user = renderForm();
    await user.type(screen.getByLabelText("Playlist name"), "Autumn focus");
    await user.click(submitButton());

    await waitFor(() => expect(submitButton()).toBeDisabled());
    expect(submitButton()).toHaveTextContent("Saving…");
  });

  it("shows the API's message when the create fails", async () => {
    vi.mocked(api.createPlaylist).mockRejectedValue(new ApiError("Genres must not be empty", 422));
    const user = renderForm();
    await user.type(screen.getByLabelText("Playlist name"), "Autumn focus");
    await user.click(submitButton());

    expect(await screen.findByText("Genres must not be empty")).toBeInTheDocument();
    expect(submitButton()).toBeEnabled();
  });
});