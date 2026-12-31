import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { queryKeys } from "@/lib/query/keys";
import userEvent from "@testing-library/user-event";

import { ApiError, api } from "@/lib/api";
import TrackRightsPage from "./page";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "t1" }),
  useRouter: () => ({ push: vi.fn() }),
}));
vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
      getTrack: vi.fn(),
      me: vi.fn(),
      listTracks: vi.fn().mockResolvedValue([]),
      updateLicence: vi.fn(),
    },
  };
});

const licenceFor = (scope: "COMPOSITION" | "RECORDING") => ({
  scope,
  basis: "UNKNOWN",
  rights_holder: null,
  source_ref: null,
  acquired_on: null,
  terms_version: null,
  terms_ref: null,
  commercial_use_allowed: null,
  youtube_use_allowed: null,
  attribution_required: false,
  attribution_text: null,
  restrictions: null,
  territory: "WORLDWIDE",
  valid_from: null,
  valid_until: null,
  content_id_conditions: null,
  updated_at: "2026-12-05T00:00:00Z",
});

const track = {
  id: "t1",
  title: "Night Drive",
  artist_or_provider: "Acme",
  source_type: "AI_PROVIDER",
  source_url: null,
  duration_seconds: null,
  created_at: "2026-12-01T00:00:00Z",
  rights_status: "PENDING",
  effective_rights_status: "PENDING",
  unmet_requirements: ["Composition: no evidence has been attached."],
  licences: [licenceFor("COMPOSITION"), licenceFor("RECORDING")],
  evidence: [
    {
      id: 1,
      description: "Terms capture",
      kind: "PROVIDER_TERMS_SNAPSHOT",
      applies_to: "BOTH",
      reference: "https://example.com/terms",
      added_by: "ana@example.com",
    },
  ],
  events: [
    {
      id: 1,
      created_at: "2026-12-02T00:00:00Z",
      event: "RIGHTS_EDITED",
      from_status: "PENDING",
      to_status: "PENDING",
      actor: "ana@example.com",
      self_approved: false,
      comments: null,
    },
  ],
    approvals: [
    {
      id: 1,
      decision: "APPROVED",
      decided_by: "bo@example.com",
      created_at: "2026-12-03T00:00:00Z",
      self_approved: true,
      comments: "Terms look fine",
    },
  ],
};

function renderPage() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <TrackRightsPage />
    </QueryClientProvider>,
  );
  return client;
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.getTrack).mockResolvedValue(track as never);
});

describe("TrackRightsPage", () => {
  it("shows the track, its checklist, both licences, evidence and the audit trail", async () => {
    vi.mocked(api.me).mockResolvedValue({ permissions: ["READ"] } as never);
    renderPage();

    expect(await screen.findByRole("heading", { name: "Night Drive" })).toBeInTheDocument();
    expect(screen.getByText("Composition: no evidence has been attached.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Composition licence" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Recording licence" })).toBeInTheDocument();
    expect(screen.getByText("Terms capture")).toBeInTheDocument();
    expect(screen.getByText("RIGHTS EDITED")).toBeInTheDocument();
    expect(screen.getByText("Terms look fine")).toBeInTheDocument();
    expect(screen.getByText(/self-approved/)).toBeInTheDocument();
  });

  it("lets an editor save each licence and add evidence", async () => {
    vi.mocked(api.me).mockResolvedValue({ permissions: ["READ", "EDIT_CONTENT"] } as never);
    renderPage();

    expect(
      await screen.findByRole("button", { name: "Save composition licence" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save recording licence" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add evidence" })).toBeInTheDocument();
  });

    it("is read-only for someone who can only read", async () => {
    vi.mocked(api.me).mockResolvedValue({ permissions: ["READ"] } as never);
    renderPage();

    await screen.findByRole("heading", { name: "Night Drive" });
    // Wait until permissions have actually loaded, so the checks below can fail.
    await waitFor(() =>
      expect(screen.queryByText("Checking permissions…")).not.toBeInTheDocument(),
    );
    expect(screen.queryByRole("button", { name: /save/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add evidence" })).not.toBeInTheDocument();
    expect(
      screen.getByText("You do not have permission to submit this track."),
    ).toBeInTheDocument();
  });

  it("keeps the page on screen when a background refresh fails", async () => {
    vi.mocked(api.me).mockResolvedValue({ permissions: ["READ"] } as never);
    const client = renderPage();
    await screen.findByRole("heading", { name: "Night Drive" });

    vi.mocked(api.getTrack).mockRejectedValue(new ApiError("Service unavailable", 503));
    await client.refetchQueries({ queryKey: queryKeys.track("t1") });

    expect(await screen.findByText(/could not refresh this track/i)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Night Drive" })).toBeInTheDocument();
  });

  it("says so when permissions cannot be checked, and offers a retry", async () => {
    vi.mocked(api.me).mockRejectedValue(new ApiError("Unauthorized", 401));
    renderPage();

    expect(await screen.findByText(/could not check your permissions/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Submit for review" })).not.toBeInTheDocument();
  });

  it("locks editing, without losing typed text, when a permission refresh fails", async () => {
    vi.mocked(api.me).mockResolvedValue({ permissions: ["READ", "EDIT_CONTENT"] } as never);
    const client = renderPage();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Description"), "Signed licence");

    vi.mocked(api.me).mockRejectedValueOnce(new ApiError("Service unavailable", 503));
    await client.refetchQueries({ queryKey: queryKeys.me });

    expect(await screen.findByText(/could not check your permissions/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^save/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add evidence" })).toBeDisabled();
    expect(screen.getByLabelText("Description")).toHaveValue("Signed licence");

    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Add evidence" })).toBeEnabled(),
    );
    expect(screen.getByLabelText("Description")).toHaveValue("Signed licence");
  });

  it("shows the API's message when the track cannot be loaded", async () => {
    vi.mocked(api.me).mockResolvedValue({ permissions: ["READ"] } as never);
    vi.mocked(api.getTrack).mockRejectedValue(new ApiError("Track not found", 404));
    renderPage();

    expect(await screen.findByText("Track not found")).toBeInTheDocument();
  });

  it("blocks other actions on the track while one is in flight", async () => {
    vi.mocked(api.me).mockResolvedValue({ permissions: ["READ", "EDIT_CONTENT"] } as never);
    vi.mocked(api.updateLicence).mockReturnValue(new Promise(() => {}) as never);
    renderPage();
    const user = userEvent.setup();

    const save = await screen.findByRole("button", { name: "Save composition licence" });
    const [compositionBasis] = screen.getAllByLabelText("Rights basis");
    await user.selectOptions(compositionBasis, "OWNED");
    await user.click(save);

    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Add evidence" })).toBeDisabled(),
    );
  });
});