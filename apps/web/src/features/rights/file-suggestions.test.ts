import { expect, it } from "vitest";

import type { AudioTags } from "@/lib/api";
import { suggestionsFrom } from "./file-suggestions";

const from = (tags: object, scope: "RECORDING" | "COMPOSITION" = "RECORDING") =>
  suggestionsFrom(tags as AudioTags, scope);

it.each([
  ["© 2024 Acme Records", "Acme Records"],
  ["(C) 2019, 2024 Acme. All rights reserved.", "Acme"],
  ["℗ 2024 Prism Ltd", "Prism Ltd"],
  ["Copyright 2024 1984 Music", "Music"],
  ["Ana", "Ana"],
])("reads the holder from %s", (copyright, holder) => {
  expect(from({ copyright }).rights_holder).toBe(holder);
});

it("suggests nothing that the file does not say", () => {
  expect(from({ copyright: "© 2024" })).toEqual({});
  expect(suggestionsFrom(null, "RECORDING")).toEqual({});
  expect(from({ publisher: "Acme" })).toEqual({ rights_holder: "Acme" });
});

it("gives an ISRC only to the recording", () => {
  expect(from({ isrc: "AUABC2400001" })).toEqual({ source_ref: "ISRC AUABC2400001" });
  expect(from({ isrc: "AUABC2400001" }, "COMPOSITION")).toEqual({});
});
