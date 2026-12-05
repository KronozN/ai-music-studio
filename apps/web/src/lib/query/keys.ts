export const queryKeys = {
  playlists: ["playlists"] as const,
  health: ["health"] as const,
  me: ["me"] as const,
  tracks: ["tracks"] as const,
  track: (id: string) => ["tracks", id] as const,
};