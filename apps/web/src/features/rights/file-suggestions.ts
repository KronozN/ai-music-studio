import type { AudioTags, LicenceScope } from "@/lib/api";
import type { LicenceFormValues } from "./licence-schema";

type Suggestions = Partial<
  Pick<LicenceFormValues, "rights_holder" | "terms_ref" | "source_ref" | "restrictions">
>;

/** "Copyright © 2019-2024 Acme Records" becomes "Acme Records". */
function holderFrom(copyright: string): string {
  return copyright
    .replace(/^(?:\s|copyright|\((?:c|p)\)|[©℗,.:-]|\d{4}(?!\d))+/i, "")
    .replace(/[\s,.]*all rights reserved\.?$/i, "")
    .trim();
}

/**
 * Licence details that the audio file mentions. Only descriptive fields: a file can never say that
 * a use is allowed, so permissions and the rights basis are left to a person.
 */
export function suggestionsFrom(
  tags: AudioTags | null | undefined,
  scope: LicenceScope,
): Suggestions {
  if (!tags) return {};
  const found: Suggestions = {
    rights_holder: (holderFrom(tags.copyright ?? "") || tags.publisher || "").slice(0, 200),
    terms_ref: (tags.licence || tags.licence_url || "").slice(0, 500),
    // An ISRC names one recording, so it says nothing about the composition.
    source_ref: scope === "RECORDING" && tags.isrc ? `ISRC ${tags.isrc}` : "",
  };
  return Object.fromEntries(Object.entries(found).filter(([, value]) => value));
}
