import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, api, type AudioTags, type Licence } from "@/lib/api";
import { LicenceForm } from "../rights/licence-form";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    api: { updateLicence: vi.fn(), listTracks: vi.fn().mockResolvedValue([]) },
  };
});

const licence: Licence = {
  scope: "COMPOSITION",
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
};

function renderForm(overrides: Partial<Licence> = {}, canEdit = true, tags?: AudioTags) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <LicenceForm
        trackId="t1"
        scope="COMPOSITION"
        licence={{ ...licence, ...overrides }}
        canEdit={canEdit}
        tags={tags}
      />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

const saveButton = () =>
  screen.getByRole("button", { name: /save composition licence|saving/i });

beforeEach(() => {
  vi.clearAllMocks();
});

describe("LicenceForm", () => {
  it("shows the saved values, with 'not confirmed' for unanswered permissions", () => {
    renderForm({
      basis: "LICENSED",
      rights_holder: "Acme Records",
      commercial_use_allowed: true,
    });

    expect(screen.getByLabelText("Rights basis")).toHaveValue("LICENSED");
    expect(screen.getByLabelText("Rights holder")).toHaveValue("Acme Records");
    expect(screen.getByLabelText("Commercial use")).toHaveValue("yes");
    expect(screen.getByLabelText("YouTube use")).toHaveValue("unknown");
  });

  it("sends the mapped payload for this scope only", async () => {
    vi.mocked(api.updateLicence).mockResolvedValue({
      licences: [{ ...licence, basis: "PROVIDER_TERMS" }],
    } as never);
    const user = renderForm();

    await user.selectOptions(
      screen.getByLabelText("Rights basis"),
      "PROVIDER_TERMS",
    );
    await user.type(
      screen.getByLabelText("Licence or provider-terms reference"),
      "Provider terms v3",
    );
    await user.selectOptions(screen.getByLabelText("Commercial use"), "yes");
    await user.selectOptions(screen.getByLabelText("YouTube use"), "yes");
    await user.click(saveButton());

    await waitFor(() => expect(api.updateLicence).toHaveBeenCalledTimes(1));
    expect(api.updateLicence).toHaveBeenCalledWith(
      "t1",
      "COMPOSITION",
      expect.objectContaining({
        basis: "PROVIDER_TERMS",
        terms_ref: "Provider terms v3",
        commercial_use_allowed: true,
        youtube_use_allowed: true,
        rights_holder: null,
        territory: "WORLDWIDE",
      }),
    );
  });

  it("rejects a validity range that ends before it starts, without calling the API", async () => {
    const user = renderForm();
    fireEvent.change(screen.getByLabelText("Valid from"), {
      target: { value: "2027-01-01" },
    });
    fireEvent.change(screen.getByLabelText("Valid until"), {
      target: { value: "2026-01-01" },
    });
    await user.click(saveButton());

    expect(
      await screen.findByText("Must not be before the start date"),
    ).toBeInTheDocument();
    expect(api.updateLicence).not.toHaveBeenCalled();
  });

  it("asks for attribution text only when attribution is required", async () => {
    const user = renderForm();
    expect(screen.queryByLabelText("Attribution text")).not.toBeInTheDocument();

    await user.click(screen.getByLabelText("Attribution required"));
    expect(screen.getByLabelText("Attribution text")).toBeInTheDocument();
  });

  it("shows the API's message when the save fails", async () => {
    vi.mocked(api.updateLicence).mockRejectedValue(new ApiError("Track not found", 404));
    const user = renderForm();
    await user.selectOptions(screen.getByLabelText("Rights basis"), "OWNED");
    await user.click(saveButton());

    expect(await screen.findByText("Track not found")).toBeInTheDocument();
    await waitFor(() => expect(saveButton()).toBeEnabled());
  });

  it("is read-only for someone who cannot edit", () => {
    renderForm({}, false);
    expect(screen.getByLabelText("Rights basis")).toBeDisabled();
    expect(
      screen.queryByRole("button", { name: /save/i }),
    ).not.toBeInTheDocument();
  });

    it("saves once when the form is submitted twice before the first request returns", async () => {
    let finish!: (value: unknown) => void;
    vi.mocked(api.updateLicence).mockReturnValue(
      new Promise((resolve) => {
        finish = resolve;
      }) as never,
    );
    const user = renderForm();
    await user.selectOptions(screen.getByLabelText("Rights basis"), "OWNED");

    // Two submits in the same tick: the second arrives before React can disable the button.
    const form = screen.getByRole("form", { name: "Composition licence" });
    fireEvent.submit(form);
    fireEvent.submit(form);
    await waitFor(() => expect(api.updateLicence).toHaveBeenCalledTimes(1));

    finish({ licences: [{ ...licence, basis: "OWNED" }] });
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(api.updateLicence).toHaveBeenCalledTimes(1);
  });

    it("keeps Save disabled until something changes", async () => {
    const user = renderForm();
    expect(saveButton()).toBeDisabled();

    await user.type(screen.getByLabelText("Rights holder"), "Acme");
    expect(saveButton()).toBeEnabled();
  });

  it("confirms a successful save and keeps the form as it was", async () => {
    vi.mocked(api.updateLicence).mockResolvedValue({
      licences: [{ ...licence, basis: "OWNED", updated_at: "2026-12-06T00:00:00Z" }],
    } as never);
    const user = renderForm();
    await user.selectOptions(screen.getByLabelText("Rights basis"), "OWNED");
    await user.click(saveButton());

    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(screen.getByLabelText("Rights basis")).toHaveValue("OWNED");
    expect(saveButton()).toBeDisabled(); // clean again
  });

  it("picks up a teammate's change without discarding what the person has typed", async () => {
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });
    const ui = (current: Licence) => (
      <QueryClientProvider client={client}>
        <LicenceForm trackId="t1" scope="COMPOSITION" licence={current} canEdit />
      </QueryClientProvider>
    );
    const { rerender } = render(ui(licence));
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Rights holder"), "Acme");

    rerender(ui({ ...licence, territory: "AU", updated_at: "2026-12-06T00:00:00Z" }));

    await waitFor(() => expect(screen.getByLabelText("Territory")).toHaveValue("AU"));
    expect(screen.getByLabelText("Rights holder")).toHaveValue("Acme");
  });

  it("offers what the file says for empty fields, and saves nothing by itself", async () => {
    const tags = { copyright: "Copyright © 2019-2024 Acme Records", licence: "CC BY 4.0" };
    const user = renderForm({ terms_ref: "Contract 12" }, true, tags as AudioTags);
    expect(screen.getByLabelText("Rights holder")).toHaveValue("");

    await user.click(screen.getByRole("button", { name: "Fill in the empty fields" }));
    expect(screen.getByLabelText("Rights holder")).toHaveValue("Acme Records");
    expect(screen.getByLabelText("Licence or provider-terms reference")).toHaveValue("Contract 12");
    expect(screen.getByLabelText("Rights basis")).toHaveValue("UNKNOWN");
    expect(screen.getByLabelText("Commercial use")).toHaveValue("unknown");
    expect(api.updateLicence).not.toHaveBeenCalled();
    expect(saveButton()).toBeEnabled();
  });

  it("offers nothing to someone who cannot edit", () => {
    renderForm({}, false, { copyright: "Acme" } as AudioTags);
    expect(screen.queryByText(/audio file mentions/)).not.toBeInTheDocument();
  });
});
