export const queryKeys = {
  playlists: ["playlists"] as const,
  playlist: (id: string) => ["playlists", id] as const,
  playlistTracks: (id: string) => ["playlists", id, "tracks"] as const,
  readiness: (id: string) => ["playlists", id, "readiness"] as const,
  renders: (id: string) => ["playlists", id, "renders"] as const,
  jobs: (playlistId: string) => ["jobs", playlistId] as const,
  health: ["health"] as const,
  me: ["me"] as const,
  tracks: ["tracks"] as const,
  removedTracks: ["removed-tracks"] as const,
  track: (id: string) => ["tracks", id] as const,
  trackMutation: (id:string) => ["track-mutation", id] as const,
};