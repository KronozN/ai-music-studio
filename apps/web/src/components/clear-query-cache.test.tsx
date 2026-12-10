import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ClearQueryCache } from "./clear-query-cache";
import { getQueryClient } from "@/lib/query/client";

describe("ClearQueryCache", () => {
  it("drops cached data so the next account never sees the previous one's", () => {
    const client = getQueryClient();
    client.setQueryData(["playlists"], [{ id: "p1", name: "Previous account's playlist" }]);

    render(<ClearQueryCache />);

    expect(client.getQueryData(["playlists"])).toBeUndefined();
  });
});