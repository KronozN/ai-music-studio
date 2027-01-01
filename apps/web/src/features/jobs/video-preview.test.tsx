import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, type Job } from "@/lib/api";
import { JobCard } from "./job-card";

vi.mock("@/lib/api", async (original) => {
  const actual = await original<typeof import("@/lib/api")>();
  return { ...actual, api: { getRenderVideo: vi.fn() } };
});

const video = {
  render_request_id: "r1",
  size_bytes: 2_000_000,
  duration_ms: 247_000,
  chapters: [
    { title: "Dawn", start_ms: 0 },
    { title: "Dusk", start_ms: 125_000 },
  ],
};

function show(job: Partial<Job>) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <JobCard
        playlistId="p1"
        canEdit
        job={{ id: "j1", kind: "RENDER_PREVIEW", steps: [], stages: [], ...job } as unknown as Job}
      />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

beforeEach(() => {
  vi.resetAllMocks();
  URL.createObjectURL = vi.fn(() => "blob:video");
  URL.revokeObjectURL = vi.fn();
});

describe("a preview video job", () => {
  it("loads the video only when asked, and offers a decision", async () => {
    vi.mocked(api.getRenderVideo).mockResolvedValue(new Blob(["v"]));
    const user = show({ status: "PENDING_REVIEW", render: video });
    expect(screen.getByText("2:05")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve" })).toBeEnabled();
    expect(api.getRenderVideo).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Watch preview" }));
    expect(await screen.findByLabelText("Preview video")).toHaveAttribute("src", "blob:video");
    expect(api.getRenderVideo).toHaveBeenCalledWith("p1", "r1", 2_000_000);
  });

  it("says why a video is no longer available", async () => {
    vi.mocked(api.getRenderVideo).mockRejectedValue(new ApiError("A track was removed.", 409));
    const user = show({ status: "COMPLETED", render: video });
    await user.click(screen.getByRole("button", { name: "Watch preview" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("A track was removed.");
  });

  it("offers no retry, because a new preview is needed", () => {
    show({ status: "FAILED", error: "The links have expired.", render: null });
    expect(screen.getByText("The links have expired.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
  });
});
