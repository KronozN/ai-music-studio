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
    api: { createTrack: vi.fn(), addAudio: vi.fn(), inspectAudio: vi.fn(), listTracks: vi.fn().mockResolvedValue([]) },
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

  const song = (name = "dawn.mp3") => new File(["abc"], name, { type: "audio/mpeg" });
  const fileInput = () => screen.getByLabelText(/^Audio file/);
  const inspection = (tags: object, seconds = 230) =>
    ({ duration_seconds: seconds, tags }) as never;

  it("fills in the length and details from the file, then adds the track and its audio", async () => {
    vi.mocked(api.inspectAudio).mockResolvedValue(
      inspection({ title: "Dawn", artist: "Ana", copyright: "© 2024 Acme" }),
    );
    vi.mocked(api.createTrack).mockResolvedValue({ id: "t9", title: "Dawn" } as never);
    vi.mocked(api.addAudio).mockResolvedValue({} as never);
    const user = renderForm();
    const file = song();
    await user.upload(fileInput(), file);

    await waitFor(() => expect(screen.getByLabelText("Title")).toHaveValue("Dawn"));
    expect(screen.getByLabelText("Artist or provider (optional)")).toHaveValue("Ana");
    expect(screen.getByLabelText(/^Length/)).toHaveValue("3:50");
    expect(screen.getByLabelText(/^Length/)).toHaveAttribute("readonly");
    expect(screen.getByText(/© 2024 Acme.*not proof/)).toBeInTheDocument();

    await user.click(addButton());
    await waitFor(() => expect(api.addAudio).toHaveBeenCalledWith("t9", file));
    expect(vi.mocked(api.createTrack).mock.calls[0][0]).toMatchObject({
      title: "Dawn",
      artist_or_provider: "Ana",
      duration_seconds: 230,
    });
    await waitFor(() => expect(screen.getByLabelText("Title")).toHaveValue(""));
    expect(screen.getByLabelText(/^Length/)).not.toHaveAttribute("readonly");
  });

  it("keeps what a person typed, and lets a second file replace only what the first filled in", async () => {
    vi.mocked(api.inspectAudio)
      .mockResolvedValueOnce(inspection({ title: "Dawn", artist: "Ana" }))
      .mockResolvedValueOnce(inspection({ title: "Dusk" }, 65));
    const user = renderForm();
    await user.type(screen.getByLabelText("Title"), "Mine");
    await user.upload(fileInput(), song());
    await waitFor(() => expect(screen.getByLabelText(/^Length/)).toHaveValue("3:50"));
    await user.upload(fileInput(), song("dusk.mp3"));
    await waitFor(() => expect(screen.getByLabelText(/^Length/)).toHaveValue("1:05"));

    expect(screen.getByLabelText("Title")).toHaveValue("Mine");
    expect(screen.getByLabelText("Artist or provider (optional)")).toHaveValue("");
  });

  it("uses the file's name when it has no title", async () => {
    vi.mocked(api.inspectAudio).mockResolvedValue(inspection({}));
    const user = renderForm();
    await user.upload(fileInput(), song("Night Drive.v2.mp3"));
    await waitFor(() => expect(screen.getByLabelText("Title")).toHaveValue("Night Drive.v2"));
    expect(screen.getByText(/says nothing about copyright/)).toBeInTheDocument();
  });

  it("refuses a file the API cannot accept and never uploads it", async () => {
    vi.mocked(api.inspectAudio).mockRejectedValue(new ApiError("This recording was removed", 409));
    vi.mocked(api.createTrack).mockResolvedValue({ id: "t9", title: "x" } as never);
    const user = renderForm();
    await user.upload(fileInput(), song());
    expect(await screen.findByText("This recording was removed")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Title"), "x");
    await user.click(addButton());
    await waitFor(() => expect(api.createTrack).toHaveBeenCalled());
    expect(api.addAudio).not.toHaveBeenCalled();
  });

  it("says so when the track was added but its audio was not", async () => {
    vi.mocked(api.inspectAudio).mockResolvedValue(inspection({ title: "Dawn" }));
    vi.mocked(api.createTrack).mockResolvedValue({ id: "t9", title: "Dawn" } as never);
    vi.mocked(api.addAudio).mockRejectedValue(new ApiError("The file could not be stored.", 503));
    const user = renderForm();
    await user.upload(fileInput(), song());
    await waitFor(() => expect(addButton()).toBeEnabled());
    await user.click(addButton());

    expect(await screen.findByText(/was added, but its audio was not/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Add the audio/ })).toHaveAttribute(
      "href",
      "/rights-management/t9",
    );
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