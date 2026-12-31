const MAX_SECONDS = 86_400; // the API's limit: 24 hours

/** 245 becomes "4:05". */
export function formatLength(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

/** Reads "4:05" or "245". Returns null for anything else. */
export function parseLength(text: string): number | null {
  const match = /^(?:(\d+):(?=\d\d$))?(\d+)$/.exec(text.trim());
  if (!match) return null;
  const [, minutes, rest] = match;
  if (minutes !== undefined && Number(rest) > 59) return null;
  const seconds = Number(minutes ?? 0) * 60 + Number(rest);
  return seconds >= 1 && seconds <= MAX_SECONDS ? seconds : null;
}

export const LENGTH_HINT = "Use minutes:seconds, such as 3:45, up to 24 hours";
