import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "./api";

vi.mock("@/lib/supabase/client", () => ({
  createClient: () => ({
    auth: { getSession: async () => ({ data: { session: { access_token: "tok" } } }) },
  }),
}));

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const upload = {
  applies_to: "BOTH" as const,
  kind: "LICENCE_DOCUMENT" as const,
  description: "Signed licence",
  reference: null,
  file: new File(["%PDF-1.4"], "licence.pdf", { type: "application/pdf" }),
};

const created = () =>
  new Response(JSON.stringify({ id: "t1" }), {
    status: 201,
    headers: { "Content-Type": "application/json" },
  });

describe("addEvidenceFile", () => {
  it("posts multipart form data and lets the browser set the content type", async () => {
    fetchMock.mockResolvedValue(created());
    await api.addEvidenceFile("t1", upload);

    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toMatch(/\/tracks\/t1\/evidence\/files$/);
    expect(init.method).toBe("POST");
    expect(init.headers["Content-Type"]).toBeUndefined();
    expect(init.headers.Authorization).toBe("Bearer tok");
    const form = init.body as FormData;
    expect(form.get("applies_to")).toBe("BOTH");
    expect(form.get("kind")).toBe("LICENCE_DOCUMENT");
    expect(form.get("description")).toBe("Signed licence");
    expect(form.has("reference")).toBe(false);
    expect((form.get("file") as File).name).toBe("licence.pdf");
  });

  it("sends the optional link when there is one", async () => {
    fetchMock.mockResolvedValue(created());
    await api.addEvidenceFile("t1", { ...upload, reference: "https://example.com/l" });

    const form = fetchMock.mock.calls[0][1].body as FormData;
    expect(form.get("reference")).toBe("https://example.com/l");
  });

  it("waits longer than the normal timeout for an upload", async () => {
    vi.useFakeTimers();
    let signal: AbortSignal | undefined;
    fetchMock.mockImplementation((_url: string, init: RequestInit) => {
      signal = init.signal ?? undefined;
      return new Promise(() => {});
    });

    void api.addEvidenceFile("t1", upload).catch(() => {});
    await vi.advanceTimersByTimeAsync(20_000);
    expect(signal?.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(45_000);
    expect(signal?.aborted).toBe(true);
  });
});

describe("transfer timeout", () => {
  const TEN_MB = 10 * 1024 * 1024;
  const bigFile = Object.defineProperty(new File(["x"], "big.pdf"), "size", { value: TEN_MB });

  it.each([
    ["upload", () => api.addEvidenceFile("t1", { ...upload, file: bigFile })],
    ["download", () => api.downloadEvidenceFile("t1", 7, TEN_MB)],
    ["download of unknown size", () => api.downloadEvidenceFile("t1", 7)],
  ])("gives a 10 MB %s time on a slow link, but not forever", async (_name, start) => {
    vi.useFakeTimers();
    let signal: AbortSignal | undefined;
    fetchMock.mockImplementation((_url: string, init: RequestInit) => {
      signal = init.signal ?? undefined;
      return new Promise(() => {});
    });

    void start().catch(() => {});
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(signal?.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(signal?.aborted).toBe(true);
  });
});

describe("JSON requests", () => {
  it("still send a JSON content type", async () => {
    fetchMock.mockResolvedValue(new Response("[]", { status: 200 }));
    await api.listTracks();
    expect(fetchMock.mock.calls[0][1].headers["Content-Type"]).toBe("application/json");
  });
});

describe("downloadEvidenceFile", () => {
  it("returns the file as a blob", async () => {
    fetchMock.mockResolvedValue(new Response("hello", { status: 200 }));
    const blob = await api.downloadEvidenceFile("t1", 7);

    expect(blob.size).toBe(5);
    expect(String(fetchMock.mock.calls[0][0])).toMatch(/\/tracks\/t1\/evidence\/7\/file$/);
  });

  it("reports the API's message when the download fails", async () => {
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify({ detail: "File storage is unavailable" }), { status: 503 }),
    );
    await expect(api.downloadEvidenceFile("t1", 7)).rejects.toMatchObject({
      message: "File storage is unavailable",
      status: 503,
    });
  });
});