import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, type Job, type JobStep } from "@/lib/api";
import { jobsPollInterval } from "@/lib/query/hooks";
import { JobsPanel } from "./jobs-panel";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
      me: vi.fn(),
      listJobs: vi.fn(),
      createJob: vi.fn(),
      decideJob: vi.fn(),
      cancelJob: vi.fn(),
      retryJob: vi.fn(),
      listTracks: vi.fn(),
      listPlaylistTracks: vi.fn(),
      setTrackLength: vi.fn(),
    },
  };
});

const step = (name: string, status: JobStep["status"], attempts = 0): JobStep => ({
  name,
  gate: name === "review",
  status,
  attempts,
});

const job = (status: Job["status"], over: Partial<Job> = {}) =>
  ({
    id: "j1",
    playlist_id: "p1",
    kind: "PIPELINE_CHECK",
    status,
    cost_cap_aud: "0.00",
    cost_aud: "0",
    plan: null,
    error: null,
    requested_by: "ana@example.com",
    created_at: "2026-12-31T00:00:00Z",
    updated_at: "2026-12-31T00:00:00Z",
    finished_at: null,
    steps: [step("prepare", "NOT_STARTED"), step("review", "NOT_STARTED"), step("finish", "NOT_STARTED")],
    stages: [],
    ...over,
  }) as Job;

const buttons = () => screen.queryAllByRole("button").map((b) => b.textContent);

async function renderPanel(jobs: Job[], permissions = ["READ", "EDIT_CONTENT"]) {
  vi.mocked(api.me).mockResolvedValue({ permissions } as never);
  vi.mocked(api.listJobs).mockResolvedValue(jobs);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <JobsPanel playlistId="p1" />
    </QueryClientProvider>,
  );
  await waitFor(() => expect(screen.queryByText("Loading…")).not.toBeInTheDocument());
  if (permissions.includes("EDIT_CONTENT")) {
    await screen.findByRole("button", { name: "Run test job" });
  }
  return userEvent.setup();
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.listTracks).mockResolvedValue([]);
  vi.mocked(api.listPlaylistTracks).mockResolvedValue([]);
});

describe("JobsPanel", () => {
  it("starts a free test job and shows it", async () => {
    vi.mocked(api.createJob).mockResolvedValue(job("PENDING"));
    const user = await renderPanel([]);
    expect(screen.getByText("No jobs yet.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Run test job" }));

    expect(await screen.findByText("Waiting to start")).toBeInTheDocument();
    expect(api.createJob).toHaveBeenCalledWith(
      "p1",
      { kind: "PIPELINE_CHECK", cost_cap_aud: 0 },
      expect.stringMatching(/^[0-9a-f]{32}$/),
    );
  });

  it("reuses the key after a failure, and takes a new one after a success", async () => {
    vi.mocked(api.createJob)
      .mockRejectedValueOnce(new ApiError("The API took too long to respond (timed out).", 0))
      .mockResolvedValue(job("PENDING"));
    const user = await renderPanel([]);
    const start = () => user.click(screen.getByRole("button", { name: "Run test job" }));

    await start();
    expect(await screen.findByText(/timed out/)).toBeInTheDocument();
    await start();
    await screen.findByText("Waiting to start");
    await start();
    await waitFor(() => expect(api.createJob).toHaveBeenCalledTimes(3));

    const [first, second, third] = vi.mocked(api.createJob).mock.calls.map((call) => call[2]);
    expect(second).toBe(first);
    expect(third).not.toBe(first);
  });

  it("asks for a plan with a cap of A$0.50", async () => {
    vi.mocked(api.createJob).mockResolvedValue(job("PENDING", { kind: "PLAYLIST_PLAN" }));
    const user = await renderPanel([]);
    await user.click(screen.getByRole("button", { name: "Plan playlist" }));
    expect(await screen.findByRole("heading", { name: "Playlist plan" })).toBeInTheDocument();
    expect(api.createJob).toHaveBeenCalledWith(
      "p1",
      { kind: "PLAYLIST_PLAN", cost_cap_aud: "0.50" },
      expect.any(String),
    );
  });

  it("asks for missing lengths, and waits for those in this playlist", async () => {
    const track = (id: string, seconds: number | null, rights_status = "PENDING") => ({
      id, title: id, duration_seconds: seconds, rights_status,
    });
    vi.mocked(api.listTracks).mockResolvedValue([
      track("Library", null), track("Mine", null), track("Known", 60), track("No", null, "REJECTED"),
    ] as never);
    vi.mocked(api.listPlaylistTracks).mockResolvedValue([
      { position: 1, track: track("Mine", null) },
    ] as never);
    vi.mocked(api.setTrackLength).mockResolvedValue({} as never);
    const user = await renderPanel([]);

    const list = await screen.findByRole("list", { name: "Tracks without a length" });
    await waitFor(() =>
      expect(within(list).getAllByRole("listitem")[0]).toHaveTextContent("Mine · in this playlist"),
    );
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByRole("button", { name: "Plan playlist" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Run test job" })).toBeEnabled();

    vi.mocked(api.listTracks).mockResolvedValue([track("Library", null), track("Mine", 200)] as never);
    await user.type(screen.getByLabelText("Length of Mine"), "3:20");
    await user.click(screen.getAllByRole("button", { name: "Save length" })[0]);
    await waitFor(() => expect(screen.getByRole("button", { name: "Plan playlist" })).toBeEnabled());
    expect(api.setTrackLength).toHaveBeenCalledWith("Mine", 200);
    expect(screen.getByText(/left out of plans until/)).toBeInTheDocument();
  });

  it("shows a plan in full before it can be approved", async () => {
    await renderPanel([
      job("PENDING_REVIEW", {
        kind: "PLAYLIST_PLAN",
        cost_cap_aud: "0.50",
        cost_aud: "0.12",
        plan: {
          provider: "fake",
          summary: "Calm first.",
          target_seconds: 1800,
          known_seconds: 245,
          tracks: [
            { id: "t1", title: "Beta", artist: "Ana", duration_seconds: 245, rights_status: "APPROVED", is_new: true },
            { id: "t2", title: "Zed", artist: null, duration_seconds: null, rights_status: "PENDING", is_new: false },
          ],
          removed: [{ id: "t3", title: "Old song" }],
        },
      }),
    ]);
    const [beta, zed] = within(
      screen.getByRole("list", { name: "Proposed tracks" }),
    ).getAllByRole("listitem");
    expect(beta).toHaveTextContent("Beta · Ana4:05New");
    expect(zed).toHaveTextContent("ZedLength unknownPENDING");
    expect(screen.getByText("Made by the test planner, not by AI.")).toBeInTheDocument();
    expect(screen.getByText(/Total 4:05 of 30:00 target, not counting 1/)).toBeInTheDocument();
    expect(screen.getByText("Not in the plan: Old song")).toBeInTheDocument();
    expect(screen.getByText(/Approving replaces/)).toBeInTheDocument();
    expect(screen.getByText(/Cost A\$0.12 of A\$0.50 cap/)).toBeInTheDocument();
  });

  it("ignores a second click while the first is on its way", async () => {
    vi.mocked(api.createJob).mockReturnValue(new Promise(() => {}));
    const user = await renderPanel([]);
    await user.dblClick(screen.getByRole("button", { name: "Run test job" }));
    expect(api.createJob).toHaveBeenCalledTimes(1);
  });

  it("shows every step, and says when one is being tried again", async () => {
    await renderPanel([
      job("PROCESSING", { steps: [step("prepare", "FAILED", 2), step("review", "NOT_STARTED")] }),
    ]);
    const [prepare, review] = within(screen.getAllByRole("list")[1]).getAllByRole("listitem");
    expect(prepare).toHaveTextContent("Failed, trying again (attempt 2)");
    expect(review).toHaveTextContent("Not started");
  });

  it.each<[Job["status"], string[]]>([
    ["PENDING", ["Cancel job"]],
    ["PROCESSING", ["Cancel job"]],
    ["PENDING_REVIEW", ["Approve", "Reject", "Cancel job"]],
    ["APPROVED", ["Cancel job"]],
    ["FAILED", ["Retry"]],
    ["COMPLETED", []],
    ["REJECTED", []],
    ["CANCELLED", []],
  ])("offers only the actions that apply when a job is %s", async (status, expected) => {
    await renderPanel([job(status)]);
    expect(buttons()).toEqual(["Plan playlist", "Run test job", ...expected]);
  });

  it.each([
    ["Approve", "PENDING_REVIEW", "decideJob", ["j1", "APPROVED"], "APPROVED", "Approved, continuing"],
    ["Reject", "PENDING_REVIEW", "decideJob", ["j1", "REJECTED"], "REJECTED", "Rejected"],
    ["Cancel job", "PROCESSING", "cancelJob", ["j1"], "CANCELLED", "Cancelled"],
    ["Retry", "FAILED", "retryJob", ["j1"], "PENDING", "Waiting to start"],
  ] as const)("%s sends the action and shows the result", async (name, from, call, args, to, label) => {
    vi.mocked(api[call]).mockResolvedValue(job(to));
    const user = await renderPanel([job(from)]);
    await user.click(screen.getByRole("button", { name }));
    expect(await screen.findByText(label)).toBeInTheDocument();
    expect(api[call]).toHaveBeenCalledWith(...args);
  });

  it("explains a refused action and shows where the job is now", async () => {
    vi.mocked(api.decideJob).mockRejectedValue(
      new ApiError("A job cannot go from CANCELLED to APPROVED.", 409),
    );
    const user = await renderPanel([job("PENDING_REVIEW")]);
    vi.mocked(api.listJobs).mockResolvedValue([job("CANCELLED")]);
    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(await screen.findByText(/cannot go from CANCELLED/)).toBeInTheDocument();
    expect(await screen.findByText("Cancelled")).toBeInTheDocument();
  });

  it("lets a viewer follow a job but not act on it", async () => {
    await renderPanel([job("PENDING_REVIEW")], ["READ"]);
    expect(
      await screen.findByText("Waiting for someone with edit access to decide."),
    ).toBeInTheDocument();
    expect(buttons()).toEqual([]);
  });

  it("folds older jobs away", async () => {
    const jobs = ["a", "b", "c", "d", "e"].map((id) => job("COMPLETED", { id }));
    const user = await renderPanel(jobs);
    expect(screen.getAllByRole("heading", { name: "Test job" })).toHaveLength(3);
    await user.click(screen.getByRole("button", { name: "Show 2 older" }));
    expect(screen.getAllByRole("heading", { name: "Test job" })).toHaveLength(5);
  });
});

describe("jobsPollInterval", () => {
  it.each<[Job["status"][], number | false]>([
    [[], false],
    [["COMPLETED", "FAILED", "REJECTED", "CANCELLED"], false],
    [["PENDING_REVIEW", "COMPLETED"], 15_000],
    [["PENDING_REVIEW", "PROCESSING"], 2_000],
    [["PENDING"], 2_000],
    [["APPROVED"], 2_000],
  ])("for %j is %s", (statuses, expected) => {
    expect(jobsPollInterval(statuses.map((s) => job(s)))).toBe(expected);
  });

  it("really polls while a job runs, and stops once it has finished", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      await renderPanel([job("PROCESSING")]);
      vi.mocked(api.listJobs).mockResolvedValue([job("COMPLETED")]);
      await vi.advanceTimersByTimeAsync(2_100);
      expect(await screen.findByText("Completed")).toBeInTheDocument();
      const calls = vi.mocked(api.listJobs).mock.calls.length;
      await vi.advanceTimersByTimeAsync(60_000);
      expect(api.listJobs).toHaveBeenCalledTimes(calls);
    } finally {
      vi.useRealTimers();
    }
  });
});
