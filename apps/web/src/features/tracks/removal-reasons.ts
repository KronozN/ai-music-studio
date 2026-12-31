import type { RemovalReason } from "@/lib/api";

export const REASON_LABELS: Record<RemovalReason, string> = {
  COPYRIGHT: "Copyright problem",
  DUPLICATE: "Duplicate",
  MISTAKE: "Added by mistake",
  OTHER: "Other",
};
