import { describe, expect, it } from "vitest";

import { MAX_EVIDENCE_FILE_BYTES } from "@/lib/api";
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

  it("requires a non-empty file within the size limit in file mode, and no link", () => {
    const check = (file: File | null) =>
      evidenceFormSchema.safeParse({ ...base, mode: "file", reference: "", file }).success;
    const sized = (size: number) =>
      Object.defineProperty(new File(["x"], "a.pdf"), "size", { value: size });
    expect(check(null)).toBe(false);
    expect(check(new File([], "a.pdf"))).toBe(false);
    expect(check(sized(MAX_EVIDENCE_FILE_BYTES + 1))).toBe(false);
    expect(check(sized(MAX_EVIDENCE_FILE_BYTES))).toBe(true);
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