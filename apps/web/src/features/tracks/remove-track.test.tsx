import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { beforeEach, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { RemoveTrack } from "./remove-track";
import { RemovedTracks } from "./removed-tracks";

const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { removeTrack: vi.fn(), listRemovedTracks: vi.fn() } };
});

function show(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
  return userEvent.setup();
}

const removed = (overrides: object = {}) => ({
  id: "t1",
  title: "Dawn",
  artist_or_provider: null,
  removal_reason: "COPYRIGHT",
  removal_note: "Claim from Acme",
  removed_by: "ana@example.com",
  removed_at: "2026-12-31T00:00:00Z",
  audio_erased_at: "2026-12-31T00:00:01Z",
  ...overrides,
});

beforeEach(() => vi.resetAllMocks());

it("asks first, needs an explanation, then removes the track and leaves the page", async () => {
  vi.mocked(api.removeTrack).mockResolvedValue(removed() as never);
  const user = show(<RemoveTrack trackId="t1" title="Dawn" />);
  await user.click(screen.getByRole("button", { name: /Remove this track/ }));
  expect(screen.getByText(/cannot be undone/)).toBeInTheDocument();

  const confirm = screen.getByRole("button", { name: "Remove permanently" });
  await user.click(confirm);
  expect(screen.getByRole("alert")).toHaveTextContent("Say what happened");
  expect(api.removeTrack).not.toHaveBeenCalled();

  await user.type(screen.getByLabelText("What happened"), " Claim from Acme ");
  await user.click(confirm);
  await waitFor(() => expect(push).toHaveBeenCalledWith("/music-library"));
  expect(api.removeTrack).toHaveBeenCalledWith("t1", {
    reason: "COPYRIGHT",
    note: "Claim from Acme",
  });
});

it("needs no explanation for a mistake, and stays on the page when removing fails", async () => {
  vi.mocked(api.removeTrack).mockRejectedValue(new ApiError("Service unavailable", 503));
  const user = show(<RemoveTrack trackId="t1" title="Dawn" />);
  await user.click(screen.getByRole("button", { name: /Remove this track/ }));
  await user.selectOptions(screen.getByLabelText("Reason"), "MISTAKE");
  await user.click(screen.getByRole("button", { name: "Remove permanently" }));

  expect(await screen.findByText("Service unavailable")).toBeInTheDocument();
  expect(api.removeTrack).toHaveBeenCalledWith("t1", { reason: "MISTAKE", note: null });
  expect(push).not.toHaveBeenCalled();
});

it("can be backed out of", async () => {
  const user = show(<RemoveTrack trackId="t1" title="Dawn" />);
  await user.click(screen.getByRole("button", { name: /Remove this track/ }));
  await user.click(screen.getByRole("button", { name: "Keep it" }));
  expect(screen.queryByRole("form")).not.toBeInTheDocument();
  expect(api.removeTrack).not.toHaveBeenCalled();
});

it("lists removed tracks and lets an unfinished erase be repeated", async () => {
  vi.mocked(api.listRemovedTracks)
    .mockResolvedValueOnce([removed({ audio_erased_at: null })] as never)
    .mockResolvedValue([removed()] as never);
  vi.mocked(api.removeTrack).mockResolvedValue(removed() as never);
  const user = show(<RemovedTracks canRemove />);

  expect(await screen.findByRole("alert")).toHaveTextContent("could not be erased");
  await user.click(screen.getByRole("button", { name: "Try erasing again" }));
  await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
  expect(screen.getByText("Claim from Acme")).toBeInTheDocument();
  expect(screen.getByText("Removed tracks (1)")).toBeInTheDocument();
});

it("does not offer the repeat to someone who may not remove tracks", async () => {
  vi.mocked(api.listRemovedTracks).mockResolvedValue([removed({ audio_erased_at: null })] as never);
  show(<RemovedTracks canRemove={false} />);
  expect(await screen.findByRole("alert")).toBeInTheDocument();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it("names the tracks that a copyright removal will reject too", async () => {
  const user = show(<RemoveTrack trackId="t1" title="Dawn" alsoUsedBy={["Dusk"]} />);
  await user.click(screen.getByRole("button", { name: /Remove this track/ }));
  expect(screen.getByText(/they will be rejected: Dusk/)).toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText("Reason"), "DUPLICATE");
  expect(screen.queryByText(/they will be rejected/)).not.toBeInTheDocument();
});
