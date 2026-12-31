import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Activity } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ApiError, MAX_AUDIO_FILE_BYTES, api, type TrackDetail } from "@/lib/api";
import { AudioPanel } from "./audio-panel";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { addAudio: vi.fn(), getAudio: vi.fn(), getAudioCheck: vi.fn() } };
});

const audio = {
  id: 1,
  file_name: "dawn.mp3",
  content_type: "audio/mpeg",
  size_bytes: 2048,
  sha256: "a",
  duration_ms: 225_400,
  sample_rate: 44_100,
  channels: 2,
  tags: null,
  added_by: "ana@example.com",
  created_at: "2026-12-31T00:00:00Z",
};

const track = (overrides: Partial<TrackDetail> = {}) =>
  ({ id: "t1", title: "Dawn", rights_status: "PENDING", audio: null, ...overrides }) as TrackDetail;

const file = () => new File(["abc"], "dawn.mp3", { type: "audio/mpeg" });

function renderPanel(value: TrackDetail, canEdit = true) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const ui = (t: TrackDetail) => (
    <QueryClientProvider client={client}>
      <AudioPanel track={t} canEdit={canEdit} />
    </QueryClientProvider>
  );
  const view = render(ui(value));
  return { ...view, show: (t: TrackDetail) => view.rerender(ui(t)) };
}

const { createObjectURL, revokeObjectURL } = URL;
beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.getAudioCheck).mockResolvedValue(null);
  URL.createObjectURL = vi.fn(() => "blob:one");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  URL.createObjectURL = createObjectURL;
  URL.revokeObjectURL = revokeObjectURL;
});

it("uploads the chosen file once", async () => {
  vi.mocked(api.addAudio).mockReturnValue(new Promise(() => {}));
  const user = userEvent.setup();
  renderPanel(track());
  await user.upload(screen.getByLabelText(/Add audio/), file());
  await user.click(screen.getByRole("button", { name: "Upload audio" }));

  expect(await screen.findByRole("button", { name: "Uploading…" })).toBeDisabled();
  expect(api.addAudio).toHaveBeenCalledTimes(1);
  expect(vi.mocked(api.addAudio).mock.calls[0][1].name).toBe("dawn.mp3");
});

it("refuses a missing or oversized file before sending anything", async () => {
  const user = userEvent.setup();
  renderPanel(track());
  await user.click(screen.getByRole("button", { name: "Upload audio" }));
  expect(screen.getByRole("alert")).toHaveTextContent("Choose a file");

  const large = file();
  Object.defineProperty(large, "size", { value: MAX_AUDIO_FILE_BYTES + 1 });
  await user.upload(screen.getByLabelText(/Add audio/), large);
  await user.click(screen.getByRole("button", { name: "Upload audio" }));
  expect(screen.getByRole("alert")).toHaveTextContent("larger than 50 MB");
  expect(api.addAudio).not.toHaveBeenCalled();
});

it("shows why the API refused a file, and keeps it chosen", async () => {
  vi.mocked(api.addAudio).mockRejectedValue(new ApiError("The file may be damaged.", 422));
  const user = userEvent.setup();
  renderPanel(track());
  await user.upload(screen.getByLabelText(/Add audio/), file());
  await user.click(screen.getByRole("button", { name: "Upload audio" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("damaged");
  expect(screen.getByLabelText<HTMLInputElement>(/Add audio/).files).toHaveLength(1);
});

it("warns before replacing the audio of an approved track", () => {
  renderPanel(track({ audio, rights_status: "APPROVED" }));
  expect(screen.getByText(/sends it back to review/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Replace audio" })).toBeInTheDocument();
});

it("lets a viewer listen but not upload, and drops the old player when the file changes", async () => {
  vi.mocked(api.getAudio).mockResolvedValue(new Blob(["abc"]));
  const user = userEvent.setup();
  const view = renderPanel(track({ audio }), false);
  expect(screen.getByText(/3:45 · 2 KB · 44.1 kHz · stereo/)).toBeInTheDocument();
  expect(screen.queryByRole("form", { name: "Audio upload" })).not.toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Listen" }));
  expect(await screen.findByLabelText("Play dawn.mp3")).toHaveAttribute("src", "blob:one");
  expect(api.getAudio).toHaveBeenCalledWith("t1", 1, 2048);

  view.show(track({ audio: { ...audio, id: 2, file_name: "new.mp3" } }));
  expect(screen.queryByLabelText("Play dawn.mp3")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Listen" })).toBeInTheDocument();
  await waitFor(() => expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:one"));
});

it("offers Listen again after leaving the page and coming back", async () => {
  vi.mocked(api.getAudio).mockResolvedValue(new Blob(["abc"]));
  const user = userEvent.setup();
  const client = new QueryClient();
  const page = (mode: "visible" | "hidden") => (
    <QueryClientProvider client={client}>
      <Activity mode={mode}>
        <AudioPanel track={track({ audio })} canEdit={false} />
      </Activity>
    </QueryClientProvider>
  );
  const view = render(page("visible"));
  await user.click(screen.getByRole("button", { name: "Listen" }));
  await screen.findByLabelText("Play dawn.mp3");

  view.rerender(page("hidden"));
  await waitFor(() => expect(screen.queryByLabelText("Play dawn.mp3")).not.toBeInTheDocument());
  view.rerender(page("visible"));
  expect(await screen.findByRole("button", { name: "Listen" })).toBeVisible();
});

it("shows what the file says, and which other tracks hold the same recording", () => {
  const tags = { title: "Dawn", copyright: "© 2024 Acme" };
  renderPanel(track({ audio: { ...audio, tags }, also_used_by: ["Dusk"] } as never));
  expect(screen.getByText("© 2024 Acme")).toBeInTheDocument();
  expect(screen.getByText(/not proof of rights/)).toBeInTheDocument();
  expect(screen.getByText("The same recording is also on: Dusk.")).toBeInTheDocument();
});
