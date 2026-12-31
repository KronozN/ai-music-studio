import { z } from "zod";

import type { EvidenceCreate, EvidenceFileUpload } from "@/lib/api";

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

// Mirrors MAX_BYTES in ams_core.evidence_files. The API checks the real file type from its content.
export const MAX_EVIDENCE_FILE_BYTES = 10 * 1024 * 1024;

export const evidenceFormSchema = z
  .object({
    applies_to: z.enum(COVERAGE_CHOICES),
    kind: z.enum(EVIDENCE_KINDS),
    description: z
      .string()
      .trim()
      .min(1, "Describe what this evidence shows")
      .max(500, "Keep this under 500 characters"),
    mode: z.enum(["link", "file"]),
    reference: z.string().trim(),
    file: z.instanceof(File).nullable(),
  })
  .superRefine((values, ctx) => {
    if (values.applies_to === "") {
      ctx.addIssue({
        code: "custom",
        path: ["applies_to"],
        message: "Choose what this evidence covers",
      });
    }
    // Only the visible field is checked, so a hidden one can never block the form.
    const issue = (path: "reference" | "file", message: string) =>
      ctx.addIssue({ code: "custom", path: [path], message });
    if (values.mode === "link") {
      if (!values.reference) issue("reference", "Add a URL or storage path");
      else if (values.reference.length > 2000) issue("reference", "Keep this under 2000 characters");
    } else if (!values.file) {
      issue("file", "Choose a file");
    } else if (values.file.size === 0) {
      issue("file", "The file is empty");
    } else if (values.file.size > MAX_EVIDENCE_FILE_BYTES) {
      issue("file", "The file is larger than 10 MB");
    }
  });

export type EvidenceFormValues = z.infer<typeof evidenceFormSchema>;

export const defaultEvidenceValues: EvidenceFormValues = {
  applies_to: "",
  kind: "PROVIDER_TERMS_SNAPSHOT",
  description: "",
  mode: "link",
  reference: "",
  file: null,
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

export function toEvidenceFileUpload(values: EvidenceFormValues): EvidenceFileUpload {
  if (values.applies_to === "" || !values.file) {
    throw new Error("applies_to and file are required"); // blocked by validation
  }
  return {
    applies_to: values.applies_to,
    kind: values.kind,
    description: values.description,
    reference: null,
    file: values.file,
  };
}
