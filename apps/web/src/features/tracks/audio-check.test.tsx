import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { audioCheckPollInterval } from "@/lib/query/hooks";
import { AudioCheck } from "./audio-check";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { getAudioCheck: vi.fn(), startAudioCheck: vi.fn() } };
});

const check = (status: string, report: object | null = null, error: string | null = null) =>
  ({ status, report, error, finished_at: null }) as never;
const report = (overrides: object = {}) => ({
  verdict: "PASSED",
  findings: [],
  decoded_ms: 230_000,
  decode_errors: 0,
  loudness_lufs: -14,
  true_peak_dbtp: -0.52,
  silences: [],
  ...overrides,
});

function show(canEdit = true) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <AudioCheck trackId="t1" audioId={1} canEdit={canEdit} />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

beforeEach(() => vi.resetAllMocks());

it("shows the verdict and the measurements", async () => {
  vi.mocked(api.getAudioCheck).mockResolvedValue(check("COMPLETED", report()));
  show();
  expect(await screen.findByText("Passed")).toBeInTheDocument();
  expect(
    screen.getByText("Playable length 3:50 · loudness -14.0 LUFS · peak -0.5 dBTP"),
  ).toBeInTheDocument();
});

it("lists what was found, and copes with a silent file", async () => {
  const findings = [{ level: "PROBLEM", message: "The file is silent." }];
  const silent = report({ verdict: "FAILED", findings, loudness_lufs: null, true_peak_dbtp: null });
  vi.mocked(api.getAudioCheck).mockResolvedValue(check("COMPLETED", silent));
  show();
  expect(await screen.findByText("Failed")).toBeInTheDocument();
  expect(screen.getByText("The file is silent.")).toBeInTheDocument();
  expect(screen.getByText("Playable length 3:50")).toBeInTheDocument();
});

it("lets an editor start a check and then shows that it is waiting", async () => {
  vi.mocked(api.getAudioCheck).mockResolvedValue(null);
  vi.mocked(api.startAudioCheck).mockResolvedValue(check("PENDING"));
  const user = show();
  await user.click(await screen.findByRole("button", { name: "Check audio" }));
  expect(await screen.findByText(/Waiting for the worker/)).toBeInTheDocument();
  expect(api.startAudioCheck).toHaveBeenCalledWith("t1", 1);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it("says why a check could not finish and offers another", async () => {
  vi.mocked(api.getAudioCheck).mockResolvedValue(check("FAILED", null, "The link has expired."));
  vi.mocked(api.startAudioCheck).mockRejectedValue(new ApiError("Try again.", 503));
  const user = show();
  expect(await screen.findByText(/The link has expired/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Check again" }));
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Try again."));
});

it("offers no button to someone who cannot edit", async () => {
  vi.mocked(api.getAudioCheck).mockResolvedValue(null);
  show(false);
  expect(await screen.findByText(/has not been checked/)).toBeInTheDocument();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it("asks again only while a check is running", () => {
  expect(audioCheckPollInterval(check("PENDING"))).toBe(2000);
  expect(audioCheckPollInterval(check("PROCESSING"))).toBe(2000);
  expect(audioCheckPollInterval(check("COMPLETED", report()))).toBe(false);
  expect(audioCheckPollInterval(null)).toBe(false);
});
