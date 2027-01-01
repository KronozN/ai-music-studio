import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { BackgroundPanel } from "./background-panel";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: {
    listBackgrounds: vi.fn(),
    addBackground: vi.fn(),
    decideBackground: vi.fn(),
    removeBackground: vi.fn(),
    getBackgroundFile: vi.fn(),
    me: vi.fn(),
  },
}));

const picture = {
  id: 7,
  file_name: "sea.jpg",
  size_bytes: 2048,
  width: 1920,
  height: 1080,
  basis: "OWNED",
  source_ref: "My photo",
  attribution_text: null,
  status: "PENDING_REVIEW",
  added_by: "a@example.com",
  created_at: "2027-01-01T00:00:00Z",
  removed_at: null,
  erased_at: null,
  events: [],
};
const nothing = { current: null, earlier: [] };

function show(data: unknown, permissions = ["READ", "EDIT_CONTENT", "REVIEW_RIGHTS"]) {
  vi.mocked(api.listBackgrounds).mockResolvedValue(data as never);
  vi.mocked(api.me).mockResolvedValue({ permissions } as never);
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <BackgroundPanel playlistId="p1" />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

beforeEach(() => {
  vi.resetAllMocks();
  URL.createObjectURL = vi.fn(() => "blob:picture");
  URL.revokeObjectURL = vi.fn();
});

describe("BackgroundPanel", () => {
  it("asks for the rights before it uploads a picture", async () => {
    const user = show(nothing);
    await user.click(await screen.findByRole("button", { name: "Upload picture" }));
    for (const text of ["Choose a picture", "Choose why you may use it", "Say where the picture comes from", "Confirm this before you upload"]) {
      expect(await screen.findByText(text)).toBeInTheDocument();
    }
    expect(api.addBackground).not.toHaveBeenCalled();

    const file = new File(["x"], "sea.jpg", { type: "image/jpeg" });
    vi.mocked(api.addBackground).mockResolvedValue({ current: picture, earlier: [] } as never);
    await user.upload(screen.getByLabelText(/Add a picture/), file);
    await user.selectOptions(screen.getByLabelText("Why you may use it"), "OWNED");
    await user.type(screen.getByLabelText(/Where it comes from/), "  My photo ");
    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "Upload picture" }));
    await waitFor(() =>
      expect(api.addBackground).toHaveBeenCalledWith("p1", {
        file,
        basis: "OWNED",
        source_ref: "My photo",
        attribution_text: null,
        use_confirmed: true,
      }),
    );
  });

  it("can only be approved once the reviewer has seen it", async () => {
    const user = show({ current: picture, earlier: [] });
    vi.mocked(api.getBackgroundFile).mockResolvedValue(new Blob(["x"]));
    vi.mocked(api.decideBackground).mockResolvedValue(nothing as never);
    expect(await screen.findByRole("button", { name: "Approve picture" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Show picture" }));
    expect(await screen.findByRole("img", { name: "Background: sea.jpg" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Approve picture" }));
    await waitFor(() => expect(api.decideBackground).toHaveBeenCalledWith("p1", 7, "APPROVED", null));
  });

  it("needs a reason to reject, and shows a refusal from the API", async () => {
    const user = show({ current: picture, earlier: [] });
    vi.mocked(api.decideBackground).mockRejectedValue(new ApiError("This picture was replaced.", 409));
    await user.click(await screen.findByRole("button", { name: "Reject picture" }));
    expect(screen.getByText("Say why this picture is rejected")).toBeInTheDocument();
    expect(api.decideBackground).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText(/Review comment/), "Blurry");
    await user.click(screen.getByRole("button", { name: "Reject picture" }));
    expect(await screen.findByText("This picture was replaced.")).toBeInTheDocument();
    expect(api.decideBackground).toHaveBeenCalledWith("p1", 7, "REJECTED", "Blurry");
  });

  it("asks before it removes, also for an earlier picture", async () => {
    const user = show({ current: null, earlier: [{ ...picture, status: "APPROVED" }] });
    vi.mocked(api.removeBackground).mockResolvedValue(nothing as never);
    await user.click(await screen.findByRole("button", { name: "Remove picture…" }));
    expect(api.removeBackground).not.toHaveBeenCalled();
    expect(screen.getByText(/every preview video that shows it/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remove permanently" }));
    await waitFor(() => expect(api.removeBackground).toHaveBeenCalledWith("p1", 7));
  });

  it("offers to finish an erasure that failed", async () => {
    show({ current: null, earlier: [{ ...picture, removed_at: "2027-01-01T00:00:00Z" }] });
    expect(await screen.findByRole("button", { name: "Try erasing again" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Show picture" })).not.toBeInTheDocument();
  });

  it("lets a viewer look but not change anything", async () => {
    show({ current: picture, earlier: [] }, ["READ"]);
    expect(await screen.findByRole("button", { name: "Show picture" })).toBeInTheDocument();
    expect(screen.getAllByRole("button")).toHaveLength(1);
  });
});
