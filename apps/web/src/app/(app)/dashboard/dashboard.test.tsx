import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { makeQueryClient } from "@/lib/query/client";
import DashboardPage from "./page";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { listPlaylists: vi.fn(), health: vi.fn() } };
});

const never = () => new Promise(() => undefined) as never;

function renderPage() {
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <DashboardPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("DashboardPage", () => {
  it("shows placeholders while both requests are loading", () => {
    vi.mocked(api.listPlaylists).mockReturnValue(never());
    vi.mocked(api.health).mockReturnValue(never());
    renderPage();
    expect(screen.getByText("–")).toBeInTheDocument();
    expect(screen.getByText("Checking…")).toBeInTheDocument();
  });

  it("shows the playlist count and Connected when both succeed", async () => {
    vi.mocked(api.listPlaylists).mockResolvedValue([{ id: "p1" }, { id: "p2" }] as never);
    vi.mocked(api.health).mockResolvedValue({ status: "ready" });
    renderPage();
    expect(await screen.findByText("2")).toBeInTheDocument();
    expect(await screen.findByText("Connected")).toBeInTheDocument();
  });

  it("shows Unreachable when the health check fails, without hiding the count", async () => {
    vi.mocked(api.listPlaylists).mockResolvedValue([{ id: "p1" }] as never);
    vi.mocked(api.health).mockRejectedValue(new ApiError("down", 0));
    renderPage();
    expect(await screen.findByText("Unreachable")).toBeInTheDocument();
    expect(await screen.findByText("1")).toBeInTheDocument();
  });

  it("keeps the dash when the playlist list fails", async () => {
    vi.mocked(api.listPlaylists).mockRejectedValue(new ApiError("Invalid or expired token.", 401));
    vi.mocked(api.health).mockResolvedValue({ status: "ready" });
    renderPage();
    expect(await screen.findByText("Connected")).toBeInTheDocument();
    expect(screen.getByText("–")).toBeInTheDocument();
  });
});