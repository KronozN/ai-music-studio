import { z } from "zod";

import type { EvidenceCreate, EvidenceFileUpload  } from "@/lib/api";

export const EVIDENCE_COVERAGE = ["BOTH", "COMPOSITION", "RECORDING"] as const;
export const EVIDENCE_KINDS = [
  "LICENCE_DOCUMENT",
  "PROVIDER_TERMS_SNAPSHOT",
  "PURCHASE_RECEIPT",
  "SOURCE_PAGE",
  "CORRESPONDENCE",
  "OTHER",
] as const;

// "" is the unselected state of the "Covers" dropdown: coverage must be a deliberate choice.
const COVERAGE_CHOICES = ["", ...EVIDENCE_COVERAGE] as const;

export const evidenceFormSchema = z
  .object({
    applies_to: z.enum(COVERAGE_CHOICES),
    kind: z.enum(EVIDENCE_KINDS),
    description: z
      .string()
      .trim()
      .min(1, "Describe what this evidence shows")
      .max(500, "Keep this under 500 characters"),
    reference: z
      .string()
      .trim()
      .min(1, "Add a URL or storage path")
      .max(2000, "Keep this under 2000 characters"),
  })
  .superRefine((values, ctx) => {
    if (values.applies_to === "") {
      ctx.addIssue({
        code: "custom",
        path: ["applies_to"],
        message: "Choose what this evidence covers",
      });
    }
  });

export type EvidenceFormValues = z.infer<typeof evidenceFormSchema>;

export const defaultEvidenceValues: EvidenceFormValues = {
  applies_to: "",
  kind: "PROVIDER_TERMS_SNAPSHOT",
  description: "",
  reference: "",
};

export function toEvidenceCreate(values: EvidenceFormValues): EvidenceCreate {
  if (values.applies_to === "") throw new Error("applies_to is required"); // blocked by validation
  return {
    applies_to: values.applies_to,
    kind: values.kind,
    description: values.description,
    reference: values.reference,
  };
}