import { describe, expect, it } from "vitest";

import { evidenceFormSchema, toEvidenceCreate } from "../rights/evidence-schema";

const base = {
  applies_to: "COMPOSITION",
  kind: "OTHER",
  description: "Terms page capture",
  mode: "link",
  reference: "https://example.com/terms",
  file: null,
} as const;

describe("evidenceFormSchema", () => {
  it("makes the person choose what the evidence covers", () => {
    const result = evidenceFormSchema.safeParse({ ...base, applies_to: "" });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues[0].path).toEqual(["applies_to"]);
      expect(result.error.issues[0].message).toBe("Choose what this evidence covers");
    }
  });

  it("requires a description and a reference", () => {
    expect(evidenceFormSchema.safeParse({ ...base, description: "  " }).success).toBe(false);
    expect(evidenceFormSchema.safeParse({ ...base, reference: "" }).success).toBe(false);
  });

  it("trims text and maps to the API payload", () => {
    const parsed = evidenceFormSchema.parse({ ...base, description: "  Terms page capture  " });
    expect(toEvidenceCreate(parsed)).toEqual({
      applies_to: "COMPOSITION",
      kind: "OTHER",
      description: "Terms page capture",
      reference: "https://example.com/terms",
    });
  });
});