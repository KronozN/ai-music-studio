import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "@/lib/api";
import RightsManagementPage from "./page";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { listTracks: vi.fn() } };
});

const row = (id: string, status: string) => ({
  id,
  title: `Track ${id}`,
  source_type: "AI_GENERATED",
  artist_or_provider: null,
  effective_rights_status: status,
});

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <RightsManagementPage />
    </QueryClientProvider>,
  );
}

const hrefs = () => screen.getAllByRole("link").map((link) => link.getAttribute("href"));

beforeEach(() => {
  vi.clearAllMocks();
});

describe("RightsManagementPage", () => {
  it("lists tracks needing attention first", async () => {
    vi.mocked(api.listTracks).mockResolvedValue([
      row("a", "APPROVED"),
      row("b", "PENDING_REVIEW"),
      row("c", "PENDING"),
    ] as never);
    renderPage();

    await screen.findByText("Track a");
    expect(hrefs()).toEqual([
      "/rights-management/b",
      "/rights-management/c",
      "/rights-management/a",
    ]);
  });

  it("puts an unrecognised status last rather than first", async () => {
    vi.mocked(api.listTracks).mockResolvedValue([
      row("x", "SOMETHING_NEW"),
      row("a", "APPROVED"),
    ] as never);
    renderPage();

    await screen.findByText("Track a");
    expect(hrefs()).toEqual(["/rights-management/a", "/rights-management/x"]);
  });
});