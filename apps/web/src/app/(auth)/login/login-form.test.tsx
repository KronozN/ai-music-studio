import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { getQueryClient } from "@/lib/query/client";
import { LoginForm } from "./login-form";

vi.mock("@/lib/auth/actions", () => ({ signIn: vi.fn() }));

describe("LoginForm", () => {
  it("drops cached API data left over from a previous session", () => {
    const client = getQueryClient();
    client.setQueryData(["tracks"], [{ id: "t1" }]);

    render(<LoginForm next="/dashboard" />);

    expect(client.getQueryData(["tracks"])).toBeUndefined();
  });
});

