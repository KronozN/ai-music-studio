import { describe, expect, it } from "vitest";

import {
  defaultLicenceValues,
  licenceFormSchema,
  toFormValues,
  toLicenceUpdate,
} from "../rights/licence-schema";

describe("licenceFormSchema", () => {
  it("accepts the defaults, so a blank draft can be saved", () => {
    expect(licenceFormSchema.safeParse(defaultLicenceValues).success).toBe(true);
  });

  it("rejects a validity range that ends before it starts", () => {
    const result = licenceFormSchema.safeParse({
      ...defaultLicenceValues,
      valid_from: "2027-01-01",
      valid_until: "2026-01-01",
    });
    expect(result.success).toBe(false);
    if (!result.success) expect(result.error.issues[0].path).toEqual(["valid_until"]);
  });

  it("accepts a one-day range", () => {
    const result = licenceFormSchema.safeParse({
      ...defaultLicenceValues,
      valid_from: "2027-01-01",
      valid_until: "2027-01-01",
    });
    expect(result.success).toBe(true);
  });

  it("rejects a malformed date", () => {
    const result = licenceFormSchema.safeParse({
      ...defaultLicenceValues,
      acquired_on: "04/12/2026",
    });
    expect(result.success).toBe(false);
  });

  it("requires a territory", () => {
    const result = licenceFormSchema.safeParse({ ...defaultLicenceValues, territory: "   " });
    expect(result.success).toBe(false);
  });

  it("trims text before it is sent", () => {
    const parsed = licenceFormSchema.parse({
      ...defaultLicenceValues,
      rights_holder: "  Acme Records  ",
    });
    expect(parsed.rights_holder).toBe("Acme Records");
  });
});

describe("toLicenceUpdate", () => {
  it("turns blanks into null and tri-state choices into booleans", () => {
    const body = toLicenceUpdate(
      licenceFormSchema.parse({
        ...defaultLicenceValues,
        basis: "PROVIDER_TERMS",
        commercial_use: "yes",
        youtube_use: "no",
      }),
    );
    expect(body).toMatchObject({
      basis: "PROVIDER_TERMS",
      commercial_use_allowed: true,
      youtube_use_allowed: false,
      rights_holder: null,
      valid_until: null,
      territory: "WORLDWIDE",
    });
  });

  it("leaves 'not confirmed' as null, never false", () => {
    const body = toLicenceUpdate(licenceFormSchema.parse(defaultLicenceValues));
    expect(body.commercial_use_allowed).toBeNull();
    expect(body.youtube_use_allowed).toBeNull();
  });

  it("round-trips a licence from the server unchanged", () => {
    const server = {
      basis: "LICENSED",
      rights_holder: "Acme Records",
      source_ref: "https://example.com/track",
      acquired_on: "2026-01-02",
      terms_version: "v3",
      terms_ref: "Licence #1",
      commercial_use_allowed: true,
      youtube_use_allowed: false,
      attribution_required: true,
      attribution_text: "Music by Acme",
      restrictions: null,
      territory: "AU, NZ",
      valid_from: null,
      valid_until: "2027-01-01",
      content_id_conditions: null,
    } as const;

    const again = toLicenceUpdate(licenceFormSchema.parse(toFormValues(server)));
    expect(again).toEqual(server);
  });
});