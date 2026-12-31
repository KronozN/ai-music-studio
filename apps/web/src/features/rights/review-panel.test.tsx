import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { ReviewPanel } from "../rights/review-panel";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
      submitRights: vi.fn(),
      decideRights: vi.fn(),
      revokeRights: vi.fn(),
      listTracks: vi.fn().mockResolvedValue([]),
    },
  };
});

interface Props {
  status?: string;
  blockers?: string[];
  canSubmit?: boolean;
  canReview?: boolean;
}

function renderPanel({
  status = "PENDING",
  blockers = [],
  canSubmit = true,
  canReview = true,
}: Props = {}) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <ReviewPanel audioId={7}
        trackId="t1"
        status={status}
        blockers={blockers}
        canSubmit={canSubmit}
        canReview={canReview}
      />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("ReviewPanel", () => {
  it("submits a complete draft for review", async () => {
    vi.mocked(api.submitRights).mockResolvedValue({} as never);
    const user = renderPanel();
    await user.click(screen.getByRole("button", { name: "Submit for review" }));

    await waitFor(() => expect(api.submitRights).toHaveBeenCalledWith("t1"));
  });

  it("lists what is missing and will not submit while blockers remain", () => {
    renderPanel({ blockers: ["Composition: no evidence has been attached."] });

    expect(screen.getByText("Resolve the checklist above before submitting.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Submit for review" })).toBeDisabled();
  });

  it("makes the reviewer explain a rejection, and sends nothing without it", async () => {
    const user = renderPanel({ status: "PENDING_REVIEW" });
    await user.click(screen.getByRole("button", { name: "Reject" }));

    expect(await screen.findByText("Say why this is being rejected")).toBeInTheDocument();
    expect(api.decideRights).not.toHaveBeenCalled();
  });

  it("sends the decision with the reviewer's comment", async () => {
    vi.mocked(api.decideRights).mockResolvedValue({} as never);
    const user = renderPanel({ status: "PENDING_REVIEW" });
    await user.type(screen.getByLabelText(/^Comment/), "Terms capture is unreadable");
    await user.click(screen.getByRole("button", { name: "Reject" }));

    await waitFor(() => expect(api.decideRights).toHaveBeenCalledTimes(1));
    expect(api.decideRights).toHaveBeenCalledWith(
      "t1",
      "REJECTED",
      "Terms capture is unreadable", 7);
  });

  it("shows no decision controls to someone who cannot review", () => {
    renderPanel({ status: "PENDING_REVIEW", canReview: false });

    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.getByText(/waiting for a reviewer/i)).toBeInTheDocument();
  });

  it("requires a reason to revoke an approval", async () => {
    vi.mocked(api.revokeRights).mockResolvedValue({} as never);
    const user = renderPanel({ status: "APPROVED" });

    await user.click(screen.getByRole("button", { name: "Revoke approval" }));
    expect(await screen.findByText("Give a reason for revoking")).toBeInTheDocument();
    expect(api.revokeRights).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Reason for revoking"), "Licence withdrawn by provider");
    await user.click(screen.getByRole("button", { name: "Revoke approval" }));
    await waitFor(() =>
      expect(api.revokeRights).toHaveBeenCalledWith("t1", "Licence withdrawn by provider"),
    );
  });

  it("shows the API's message, such as the four-eyes rule", async () => {
    vi.mocked(api.decideRights).mockRejectedValue(
      new ApiError("A different reviewer must approve this track", 409),
    );
    const user = renderPanel({ status: "PENDING_REVIEW" });
    await user.click(screen.getByRole("button", { name: "Approve" }));

    expect(
      await screen.findByText("A different reviewer must approve this track"),
    ).toBeInTheDocument();
  });
  it("does not offer submit for a rejected track", () => {
    renderPanel({ status: "REJECTED" });

    expect(screen.queryByRole("button", { name: "Submit for review" })).not.toBeInTheDocument();
    expect(screen.getByText(/change its licence details to reopen/i)).toBeInTheDocument();
  });

  it("tells someone who cannot submit that they cannot, and nothing else", () => {
    renderPanel({ canSubmit: false, blockers: ["Composition: no evidence has been attached."] });

    expect(screen.getByText("You do not have permission to submit this track.")).toBeInTheDocument();
    expect(screen.queryByText(/resolve the checklist/i)).not.toBeInTheDocument();
  });

  it("does not show a rejected track's reopen hint to someone who cannot edit", () => {
    renderPanel({ status: "REJECTED", canSubmit: false });
    expect(screen.queryByText(/change its licence details/i)).not.toBeInTheDocument();
  });

  it("clears the reject error once the reviewer starts typing", async () => {
    const user = renderPanel({ status: "PENDING_REVIEW" });
    await user.click(screen.getByRole("button", { name: "Reject" }));
    await screen.findByText("Say why this is being rejected");

    await user.type(screen.getByLabelText(/^Comment/), "x");
    expect(screen.queryByText("Say why this is being rejected")).not.toBeInTheDocument();
  });
});
