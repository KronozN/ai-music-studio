import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, type Evidence } from "@/lib/api";
import { saveBlob } from "@/lib/download";
import { EvidenceProof, isHttpUrl } from "./evidence-proof";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, api: { downloadEvidenceFile: vi.fn() } };
});
vi.mock("@/lib/download", () => ({ saveBlob: vi.fn() }));

const item = (over: Partial<Evidence>) =>
  ({
    id: 7,
    applies_to: "BOTH",
    kind: "OTHER",
    description: "d",
    reference: null,
    added_by: "x",
    ...over,
  }) as Evidence;

function renderProof(evidence: Evidence) {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  const view = render(
    <QueryClientProvider client={client}>
      <EvidenceProof trackId="t1" item={evidence} />
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), ...view };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("isHttpUrl", () => {
  it.each(["https://example.com/a", "http://example.com"])("accepts %s", (v) => {
    expect(isHttpUrl(v)).toBe(true);
  });
  it.each(["javascript:alert(1)", "ftp://x.com", "Contract ref: 123", "", "data:text/html,x"])(
    "rejects %j",
    (v) => {
      expect(isHttpUrl(v)).toBe(false);
    },
  );
});

describe("EvidenceProof", () => {
  it("renders an https reference as a safe link", () => {
    renderProof(item({ reference: "https://example.com/licence" }));
    const link = screen.getByRole("link", { name: "https://example.com/licence" });
    expect(link).toHaveAttribute("href", "https://example.com/licence");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it.each(["Contract ref: 123", "javascript:alert(1)", "ftp://old.example.com/x"])(
    "renders %j as plain text, never as a link",
    (reference) => {
      renderProof(item({ reference }));
      expect(screen.getByText(reference)).toBeInTheDocument();
      expect(screen.queryByRole("link")).not.toBeInTheDocument();
    },
  );

  it("renders nothing when there is neither a link nor a file", () => {
    const { container } = renderProof(item({ reference: null }));
    expect(container).toBeEmptyDOMElement();
  });

  it.each([
    [1023, "1023 B"],
    [1024, "1 KB"],
    [1_047_000, "1022 KB"],
    [1_048_500, "1.0 MB"],
    [1_048_576, "1.0 MB"],
  ])("shows %i bytes as %s", (size_bytes, text) => {
    renderProof(item({ file_name: "licence.pdf", size_bytes }));
    expect(screen.getByText(`licence.pdf · ${text}`)).toBeInTheDocument();
  });

  it("offers a download for an uploaded file", async () => {
    const blob = new Blob(["x"]);
    vi.mocked(api.downloadEvidenceFile).mockResolvedValue(blob);
    const { user } = renderProof(item({ file_name: "licence.pdf", size_bytes: 2048 }));

    expect(screen.getByText(/licence\.pdf · 2 KB/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Download" }));

    await waitFor(() => expect(saveBlob).toHaveBeenCalledWith(blob, "licence.pdf"));
    expect(api.downloadEvidenceFile).toHaveBeenCalledWith("t1", 7, 2048);
  });

  it("shows a failed download and clears the message on retry", async () => {
    vi.mocked(api.downloadEvidenceFile)
      .mockRejectedValueOnce(new ApiError("File storage is unavailable", 503))
      .mockReturnValueOnce(new Promise(() => {}));
    const { user } = renderProof(item({ file_name: "licence.pdf", size_bytes: 10 }));

    await user.click(screen.getByRole("button", { name: "Download" }));
    expect(await screen.findByText("File storage is unavailable")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Download" }));
    await waitFor(() =>
      expect(screen.queryByText("File storage is unavailable")).not.toBeInTheDocument(),
    );
  });
});