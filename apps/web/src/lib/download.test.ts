import { afterEach, describe, expect, it, vi } from "vitest";

import { saveBlob } from "./download";

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("saveBlob", () => {
  it("saves under the given name and releases the object URL afterwards", () => {
    vi.useFakeTimers();
    URL.createObjectURL = vi.fn(() => "blob:test");
    URL.revokeObjectURL = vi.fn();
    let link: HTMLAnchorElement | undefined;
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      link = this;
    });

    saveBlob(new Blob(["x"]), "licence.pdf");

    expect(link?.download).toBe("licence.pdf");
    expect(link?.href).toBe("blob:test");
    expect(document.querySelector("a[download]")).toBeNull(); // the temporary link is removed
    vi.runAllTimers();
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:test");
  });
});