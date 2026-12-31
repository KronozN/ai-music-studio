import { afterEach, expect, it, vi } from "vitest";

import { api } from "./api";

vi.mock("@/lib/supabase/client", () => ({
  createClient: () => ({
    auth: { getSession: async () => ({ data: { session: { access_token: "tok" } } }) },
  }),
}));

afterEach(() => vi.unstubAllGlobals());

it("sends the idempotency key alongside the usual headers", async () => {
  const fetchMock = vi.fn().mockResolvedValue(new Response("{}", { status: 202 }));
  vi.stubGlobal("fetch", fetchMock);
  await api.createJob("p1", { kind: "PIPELINE_CHECK", cost_cap_aud: 0 }, "key-12345");

  const [url, init] = fetchMock.mock.calls[0];
  expect(String(url)).toMatch(/\/playlists\/p1\/jobs$/);
  expect(init.headers).toEqual({
    "Content-Type": "application/json",
    Authorization: "Bearer tok",
    "Idempotency-Key": "key-12345",
  });
});
