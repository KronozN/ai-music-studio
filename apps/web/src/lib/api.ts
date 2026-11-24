import { createClient } from "@/lib/supabase/client";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

// PLACEHOLDER identity until real auth exists. Anyone can send any value.
const ACTOR = "local-dev";

export class ApiError extends Error {
  status: number;
  blockers: string[];
  constructor(message: string, status: number, blockers: string[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.blockers = blockers;
  }
}

export type Playlist = {
  id: string;
  name: string;
  description: string | null;
  genres: string[];
  target_duration_minutes: number;
  mood: string | null;
  status: string;
  created_at: string;
};
export type PlaylistCreate = {
  name: string;
  description?: string | null;
  genres: string[];
  target_duration_minutes: number;
  mood?: string | null;
};

export type SourceType = "AI_GENERATED" | "PUBLIC_DOMAIN" | "LICENSED";
export type RightsStatus = "PENDING" | "PENDING_REVIEW" | "APPROVED" | "REJECTED";
export type RightsBasis =
  | "UNKNOWN" | "PUBLIC_DOMAIN" | "LICENSED" | "OWNED" | "PROVIDER_TERMS";
export type EvidenceKind =
  | "LICENCE_DOCUMENT" | "PROVIDER_TERMS_SNAPSHOT" | "PURCHASE_RECEIPT"
  | "SOURCE_PAGE" | "CORRESPONDENCE" | "OTHER";

export type TrackSummary = {
  id: string;
  title: string;
  source_type: SourceType;
  artist_or_provider: string | null;
  source_url: string | null;
  duration_seconds: number | null;
  rights_status: RightsStatus;
  effective_rights_status: string;
  created_at: string;
};
export type TrackCreate = {
  title: string;
  source_type: SourceType;
  artist_or_provider?: string | null;
  source_url?: string | null;
  duration_seconds?: number | null;
};
export type Rights = {
  composition_basis: RightsBasis;
  recording_basis: RightsBasis;
  commercial_use_allowed: boolean | null;
  youtube_use_allowed: boolean | null;
  attribution_required: boolean;
  attribution_text: string | null;
  licence_terms_ref: string | null;
  licence_expires_on: string | null;
  updated_at: string;
};
export type RightsUpdate = Omit<Rights, "updated_at">;
export type Evidence = {
  id: number;
  kind: EvidenceKind;
  description: string;
  reference: string;
  added_by: string;
  created_at: string;
};
export type RightsEvent = {
  id: number;
  event: string;
  from_status: string | null;
  to_status: string;
  actor: string;
  comments: string | null;
  created_at: string;
};
export type TrackDetail = TrackSummary & {
  rights: Rights;
  evidence: Evidence[];
  events: RightsEvent[];
  unmet_requirements: string[];
};

export type PlaylistTrack = { position: number; track: TrackSummary };
export type Blocker = {
  track_id: string | null;
  title: string | null;
  position: number | null;
  reason: string;
};
export type Readiness = { playlist_id: string; ready: boolean; blockers: Blocker[] };
export type RenderRequest = {
  id: string;
  playlist_id: string;
  render_type: "PREVIEW" | "FINAL";
  status: string;
  manifest: { track_id: string; title: string; position: number; approval_event_id: number | null }[];
  requested_by: string;
  created_at: string;
};

export type Me = {
  user: { id: string; email: string | null };
  workspace: { id: string; name: string; role: string };
};


async function authHeaders(): Promise<Record<string, string>> {
  const { data } = await createClient().auth.getSession();
  const token = data.session?.access_token;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      "X-Actor": ACTOR,
      ...(await authHeaders()),
      ...init?.headers,
    },
    cache: "no-store",
  });
  } catch {
    throw new ApiError("Request failed", 500, []);
  }

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    let blockers: string[] = [];
    try {
      const body = await res.json();
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body.detail)) {
        message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
      }
      if (Array.isArray(body.blockers)) blockers = body.blockers;
    } catch {
      /* keep the defaults */
    }
    throw new ApiError(message, res.status, blockers);
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  health: () => request<{ status: string }>("/health/ready"),
  me: () => request<Me>("/me"),

  listPlaylists: () => request<Playlist[]>("/playlists"),
  getPlaylist: (id: string) => request<Playlist>(`/playlists/${id}`),
  createPlaylist: (payload: PlaylistCreate) =>
    request<Playlist>("/playlists", json("POST", payload)),

  listTracks: () => request<TrackSummary[]>("/tracks"),
  getTrack: (id: string) => request<TrackDetail>(`/tracks/${id}`),
  createTrack: (payload: TrackCreate) =>
    request<TrackSummary>("/tracks", json("POST", payload)),
  updateRights: (id: string, payload: RightsUpdate) =>
    request<TrackDetail>(`/tracks/${id}/rights`, json("PUT", payload)),
  addEvidence: (id: string, payload: { kind: EvidenceKind; description: string; reference: string }) =>
    request<TrackDetail>(`/tracks/${id}/evidence`, json("POST", payload)),
  submitRights: (id: string) =>
    request<TrackDetail>(`/tracks/${id}/rights/submit`, json("POST")),
  decideRights: (id: string, decision: "APPROVED" | "REJECTED", comments: string | null) =>
    request<TrackDetail>(`/tracks/${id}/rights/decision`, json("POST", { decision, comments })),

  listPlaylistTracks: (id: string) => request<PlaylistTrack[]>(`/playlists/${id}/tracks`),
  addPlaylistTrack: (id: string, trackId: string) =>
    request<PlaylistTrack[]>(`/playlists/${id}/tracks`, json("POST", { track_id: trackId })),
  removePlaylistTrack: (id: string, trackId: string) =>
    request<PlaylistTrack[]>(`/playlists/${id}/tracks/${trackId}`, json("DELETE")),
  getReadiness: (id: string) => request<Readiness>(`/playlists/${id}/render-readiness`),
  requestRender: (id: string, renderType: "PREVIEW" | "FINAL") =>
    request<RenderRequest>(`/playlists/${id}/render-requests`, json("POST", { render_type: renderType })),
  listRenders: (id: string) => request<RenderRequest[]>(`/playlists/${id}/render-requests`),
};