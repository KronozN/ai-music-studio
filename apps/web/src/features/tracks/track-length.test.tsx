import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";

import { TrackLength } from "./track-length";

it("shows the measured length when audio arrives while the length is being edited", async () => {
  const client = new QueryClient();
  const ui = (seconds: number, canEdit: boolean) => (
    <QueryClientProvider client={client}>
      <TrackLength track={{ id: "t1", title: "Dawn", duration_seconds: seconds }} canEdit={canEdit} />
    </QueryClientProvider>
  );
  const view = render(ui(200, true));
  await userEvent.click(screen.getByRole("button", { name: "Edit length of Dawn" }));
  view.rerender(ui(225, false));
  expect(screen.getByText("3:45")).toBeInTheDocument();
  expect(screen.queryByText("No length")).not.toBeInTheDocument();
});
