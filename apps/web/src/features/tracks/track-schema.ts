import { z } from "zod";

import type { api, SourceType } from "@/lib/api";
import { LENGTH_HINT, parseLength } from "./length";

export const SOURCE_TYPES = ["AI_GENERATED", "PUBLIC_DOMAIN", "LICENSED"] as const satisfies readonly SourceType[];

function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export const trackFormSchema = z.object({
  title: z.string().trim().min(1, "Enter a title"),
  source_type: z.enum(SOURCE_TYPES),
  artist_or_provider: z.string().trim(),
  source_url: z
    .string()
    .trim()
    .refine((value) => value === "" || isHttpUrl(value), "Enter a full http or https URL"),
  duration_seconds: z
    .string()
    .trim()
    .refine((value) => value === "" || parseLength(value) !== null, LENGTH_HINT),
});

export type TrackFormValues = z.infer<typeof trackFormSchema>;
export type TrackPayload = Parameters<typeof api.createTrack>[0];

export const defaultTrackValues: TrackFormValues = {
  title: "",
  source_type: "AI_GENERATED",
  artist_or_provider: "",
  source_url: "",
  duration_seconds: "",
};

export function toTrackPayload(values: TrackFormValues): TrackPayload {
  return {
    title: values.title,
    source_type: values.source_type,
    artist_or_provider: values.artist_or_provider || null,
    source_url: values.source_url || null,
    duration_seconds: parseLength(values.duration_seconds),
  };
}