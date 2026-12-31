import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api } from "@/lib/api";
import { EvidenceForm } from "../rights/evidence-form";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: {
      addEvidence: vi.fn(),
      addEvidenceFile: vi.fn(),
      listTracks: vi.fn().mockResolvedValue([]),
    },
  };
});

function renderForm() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <EvidenceForm trackId="t1" />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

const addButton = () => screen.getByRole("button", { name: /add evidence|adding/i });

beforeEach(() => {
  vi.clearAllMocks();
});

describe("EvidenceForm", () => {
  it("will not send evidence until the person says what it covers", async () => {
    const user = renderForm();
    await user.type(screen.getByLabelText("Description"), "Terms page capture");
    await user.type(screen.getByLabelText("URL or storage path"), "https://example.com/terms");
    await user.click(addButton());

    expect(await screen.findByText("Choose what this evidence covers")).toBeInTheDocument();
    expect(api.addEvidence).not.toHaveBeenCalled();
  });

  it("sends the evidence and clears the form on success", async () => {
    vi.mocked(api.addEvidence).mockResolvedValue({ id: "t1" } as never);
    const user = renderForm();
    await user.selectOptions(screen.getByLabelText("Covers"), "RECORDING");
    await user.type(screen.getByLabelText("Description"), "Terms page capture");
    await user.type(screen.getByLabelText("URL or storage path"), "https://example.com/terms");
    await user.click(addButton());

    await waitFor(() => expect(api.addEvidence).toHaveBeenCalledTimes(1));
    expect(api.addEvidence).toHaveBeenCalledWith("t1", {
      applies_to: "RECORDING",
      kind: "PROVIDER_TERMS_SNAPSHOT",
      description: "Terms page capture",
      reference: "https://example.com/terms",
    });
    await waitFor(() => expect(screen.getByLabelText("Description")).toHaveValue(""));
  });

  it("uploads a chosen file instead of a link", async () => {
    vi.mocked(api.addEvidenceFile).mockResolvedValue({ id: "t1" } as never);
    const user = renderForm();
    const file = new File(["%PDF-1.7"], "licence.pdf", { type: "application/pdf" });
    await user.selectOptions(screen.getByLabelText("Covers"), "BOTH");
    await user.type(screen.getByLabelText("Description"), "Signed licence");
    await user.click(screen.getByLabelText("Upload a file"));
    await user.click(addButton());
    expect(await screen.findByText("Choose a file")).toBeInTheDocument();
    expect(api.addEvidenceFile).not.toHaveBeenCalled();

    await user.upload(screen.getByLabelText(/^File/), file);
    await user.click(addButton());

    await waitFor(() => expect(api.addEvidenceFile).toHaveBeenCalledTimes(1));
    const [id, input] = vi.mocked(api.addEvidenceFile).mock.calls[0];
    expect(id).toBe("t1");
    expect(input).toEqual({
      applies_to: "BOTH",
      kind: "PROVIDER_TERMS_SNAPSHOT",
      description: "Signed licence",
      reference: null,
      file,
    });
    expect(input.file).toBe(file);
    expect(api.addEvidence).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.getByLabelText("Description")).toHaveValue(""));
  });

  it("forgets the chosen file when switching to a link and back", async () => {
    const user = renderForm();
    await user.selectOptions(screen.getByLabelText("Covers"), "BOTH");
    await user.type(screen.getByLabelText("Description"), "Signed licence");
    await user.click(screen.getByLabelText("Upload a file"));
    await user.upload(screen.getByLabelText(/^File/), new File(["x"], "licence.pdf"));
    await user.click(screen.getByLabelText("Link"));
    await user.click(screen.getByLabelText("Upload a file"));
    await user.click(addButton());

    expect(await screen.findByText("Choose a file")).toBeInTheDocument();
    expect(api.addEvidenceFile).not.toHaveBeenCalled();
  });

  it("shows the API's message when adding fails", async () => {
    vi.mocked(api.addEvidence).mockRejectedValue(new ApiError("Track not found", 404));
    const user = renderForm();
    await user.selectOptions(screen.getByLabelText("Covers"), "BOTH");
    await user.type(screen.getByLabelText("Description"), "x");
    await user.type(screen.getByLabelText("URL or storage path"), "y");
    await user.click(addButton());

    expect(await screen.findByText("Track not found")).toBeInTheDocument();
  });
});