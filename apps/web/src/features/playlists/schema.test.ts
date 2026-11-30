import { describe, expect, it } from "vitest";
import { parseGenres, playlistFormSchema, toPlaylistCreate } from "./schema";

const valid = { name: "Autumn focus", genres: "Lo-fi, Ambient", durationMinutes: "45" as const };
const GENRE_MESSAGE = "Enter between 1 and 8 genres, separated by commas.";

describe("parseGenres", () => {
  it("splits on commas, trims and drops blanks", () => {
    expect(parseGenres(" Lo-fi , ,Ambient,, ")).toEqual(["Lo-fi", "Ambient"]);
  });

  it("drops case-insensitive duplicates, keeping the first spelling", () => {
    expect(parseGenres("Lo-fi, lo-fi, LO-FI, Jazz")).toEqual(["Lo-fi", "Jazz"]);
  });
});

describe("playlistFormSchema", () => {
  it("accepts a valid playlist", () => {
    expect(playlistFormSchema.safeParse(valid).success).toBe(true);
  });

  it("rejects a one character name", () => {
    const result = playlistFormSchema.safeParse({ ...valid, name: "x" });
    expect(result.success).toBe(false);
    expect(result.error?.issues[0].message).toBe("Enter a name of at least 2 characters.");
  });

  it("trims the name before checking its length", () => {
    expect(playlistFormSchema.safeParse({ ...valid, name: " x " }).success).toBe(false);
  });

  it("rejects genres that are only commas and spaces", () => {
    const result = playlistFormSchema.safeParse({ ...valid, genres: " , ," });
    expect(result.error?.issues[0].message).toBe(GENRE_MESSAGE);
  });

  it("rejects nine genres but accepts eight", () => {
    expect(playlistFormSchema.safeParse({ ...valid, genres: "a,b,c,d,e,f,g,h,i" }).success).toBe(false);
    expect(playlistFormSchema.safeParse({ ...valid, genres: "a,b,c,d,e,f,g,h" }).success).toBe(true);
  });

  it("rejects a duration other than 30, 45 or 60", () => {
    expect(playlistFormSchema.safeParse({ ...valid, durationMinutes: "90" }).success).toBe(false);
  });
});

describe("toPlaylistCreate", () => {
  it("builds the API payload", () => {
    expect(
      toPlaylistCreate({ name: "Autumn focus", genres: "Lo-fi, lo-fi, Ambient", durationMinutes: "60" }),
    ).toEqual({ name: "Autumn focus", genres: ["Lo-fi", "Ambient"], target_duration_minutes: 60 });
  });
});