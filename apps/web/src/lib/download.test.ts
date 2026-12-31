import { afterEach, describe, expect, it, vi } from "vitest";

import { saveBlob } from "./download";

// jsdom does not implement these, so they are assigned rather than spied on.
const { createObjectURL, revokeObjectURL } = URL;

afterEach(() => {
  Object.assign(URL, { createObjectURL, revokeObjectURL });
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("saveBlob", () => {
  it("saves under the given name and releases the object URL afterwards", () => {
    vi.useFakeTimers();
    URL.createObjectURL = vi.fn(() => "blob:test");
    URL.revokeObjectURL = vi.fn();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    saveBlob(new Blob(["x"]), "licence.pdf");

    expect(click).toHaveBeenCalledTimes(1);
    const link = click.mock.contexts[0] as HTMLAnchorElement | undefined;
    expect(link?.download).toBe("licence.pdf");
    expect(link?.href).toBe("blob:test");
    expect(document.querySelector("a[download]")).toBeNull(); // the temporary link is removed
    vi.runAllTimers();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:test");
  });
});