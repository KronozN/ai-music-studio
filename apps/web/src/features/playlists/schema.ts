import { z } from "zod";
import type { PlaylistCreate } from "@/lib/api";

export const DURATION_OPTIONS = ["30", "45", "60"] as const;
const MAX_GENRES = 8;

/** Split comma-separated text into trimmed, non-empty genres without case-insensitive repeats. */
export function parseGenres(text: string): string[] {
  const seen = new Set<string>();
  const genres: string[] = [];
  for (const part of text.split(",")) {
    const genre = part.trim();
    const key = genre.toLowerCase();
    if (genre && !seen.has(key)) {
      seen.add(key);
      genres.push(genre);
    }
  }
  return genres;
}

export const playlistFormSchema = z.object({
  name: z
    .string()
    .trim()
    .min(2, "Enter a name of at least 2 characters.")
    .max(120, "Keep the name under 120 characters."),
  genres: z.string().refine((text) => {
    const count = parseGenres(text).length;
    return count >= 1 && count <= MAX_GENRES;
  }, `Enter between 1 and ${MAX_GENRES} genres, separated by commas.`),
  durationMinutes: z.enum(DURATION_OPTIONS),
});

export type PlaylistFormValues = z.infer<typeof playlistFormSchema>;

export function toPlaylistCreate(values: PlaylistFormValues): PlaylistCreate {
  return {
    name: values.name,
    genres: parseGenres(values.genres),
    target_duration_minutes: Number(values.durationMinutes),
  };
}