import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { TrackForm } from "../tracks/track-form";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: { createTrack: vi.fn(), listTracks: vi.fn().mockResolvedValue([]) },
  };
});

function renderForm() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <TrackForm />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

const addButton = () => screen.getByRole("button", { name: /add track|saving/i });

beforeEach(() => {
  vi.clearAllMocks();
});

describe("TrackForm", () => {
  it("asks for a title and sends nothing without one", async () => {
    const user = renderForm();
    await user.click(addButton());

    expect(await screen.findByText("Enter a title")).toBeInTheDocument();
    expect(api.createTrack).not.toHaveBeenCalled();
  });

  it("sends the mapped payload and clears the form", async () => {
    vi.mocked(api.createTrack).mockResolvedValue({ id: "t9" } as never);
    const user = renderForm();

    await user.type(screen.getByLabelText("Title"), "  Night Drive  ");
    await user.selectOptions(screen.getByLabelText("Source"), "LICENSED");
    await user.type(screen.getByLabelText("Artist or provider (optional)"), "Acme");
    await user.type(screen.getByLabelText("Source URL (optional)"), "https://example.com/a");
    await user.type(screen.getByLabelText("Length, such as 3:45 (needed for planning)"), "3:00");
    await user.click(addButton());

    await waitFor(() => expect(api.createTrack).toHaveBeenCalledTimes(1));
    expect(api.createTrack).toHaveBeenCalledWith({
      title: "Night Drive",
      source_type: "LICENSED",
      artist_or_provider: "Acme",
      source_url: "https://example.com/a",
      duration_seconds: 180,
    });
    await waitFor(() => expect(screen.getByLabelText("Title")).toHaveValue(""));
  });

  it("sends null for the optional fields left blank", async () => {
    vi.mocked(api.createTrack).mockResolvedValue({ id: "t9" } as never);
    const user = renderForm();
    await user.type(screen.getByLabelText("Title"), "Night Drive");
    await user.click(addButton());

    await waitFor(() => expect(api.createTrack).toHaveBeenCalledTimes(1));
    expect(api.createTrack).toHaveBeenCalledWith({
      title: "Night Drive",
      source_type: "AI_GENERATED",
      artist_or_provider: null,
      source_url: null,
      duration_seconds: null,
    });
  });

  it("rejects a malformed URL or duration without calling the API", async () => {
    const user = renderForm();
    await user.type(screen.getByLabelText("Title"), "Night Drive");
    await user.type(screen.getByLabelText("Source URL (optional)"), "not a url");
    await user.type(screen.getByLabelText("Length, such as 3:45 (needed for planning)"), "0");
    await user.click(addButton());

    expect(await screen.findByText("Enter a full http or https URL")).toBeInTheDocument();
    expect(screen.getByText(/Use minutes:seconds/)).toBeInTheDocument();
    expect(api.createTrack).not.toHaveBeenCalled();
  });

  it("shows the API's message when adding fails", async () => {
    vi.mocked(api.createTrack).mockRejectedValue(new ApiError("Track limit reached", 409));
    const user = renderForm();
    await user.type(screen.getByLabelText("Title"), "Night Drive");
    await user.click(addButton());

    expect(await screen.findByText("Track limit reached")).toBeInTheDocument();
    expect(addButton()).toBeEnabled();
  });
});