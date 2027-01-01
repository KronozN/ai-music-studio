import { createClient } from "@/lib/supabase/client";
import type { components } from "@ai-music-studio/shared-types";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export class ApiError extends Error {
  status: number; // 0 means the API could not be reached, or the request timed out
  blockers: string[];
  retryAfterMs?: number;
  constructor(message: string, status: number, blockers: string[] = [], retryAfterMs?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.blockers = blockers;
    this.retryAfterMs = retryAfterMs;
  }
}

type Schemas = components["schemas"];

// The names below are the ones the pages already import. Only their source changed.
export type Playlist = Schemas["PlaylistRead"];
export type PlaylistCreate = Schemas["PlaylistCreate"];
export type SourceType = Schemas["SourceType"];
export type RightsStatus = Schemas["RightsStatus"];
export type RightsBasis = Schemas["RightsBasis"];
export type EvidenceKind = Schemas["EvidenceKind"];
export type TrackSummary = Schemas["TrackRead"];
export type TrackCreate = Schemas["TrackCreate"];
export type TrackAudio = Schemas["AudioRead"];
export type AudioCheckResult = Schemas["AudioCheckRead"];
export type AudioReport = Schemas["AudioReport"];
export type AudioTags = Schemas["AudioTags"];
export type AudioInspection = Schemas["AudioInspection"];
export type RemovalReason = Schemas["RemovalReason"];
export type TrackRemoval = Schemas["TrackRemoval"];
export type RemovedTrack = Schemas["RemovedTrackRead"];
export type Licence = Schemas["LicenceRead"];
export type LicenceScope = Schemas["LicenceScope"];
export type LicenceUpdate = Schemas["LicenceUpdate"];
export type Approval = Schemas["ApprovalRead"];
export type Evidence = Schemas["EvidenceRead"];
export type EvidenceCreate = Schemas["EvidenceCreate"];
export type EvidenceCoverage = Schemas["EvidenceCoverage"];
export type RightsEvent = Schemas["EventRead"];
export type TrackDetail = Schemas["TrackDetail"];
export type PlaylistTrack = Schemas["PlaylistTrackRead"];
export type Blocker = Schemas["Blocker"];
export type Readiness = Schemas["RenderReadiness"];
export type RenderRequest = Schemas["RenderRequestRead"];
export type Background = Schemas["BackgroundRead"];
export type PlaylistBackgrounds = Schemas["PlaylistBackgroundsRead"];
export type BackgroundDecision = Schemas["BackgroundDecision"]["decision"];
// OpenAPI describes the file as a string, so only that field is replaced.
export type BackgroundUpload = Omit<
  Schemas["Body_add_background_api_v1_playlists__playlist_id__backgrounds_post"],
  "file"
> & { file: File };
export type Me = Schemas["MeResponse"];
export type Job = Schemas["JobDetail"];
export type PlaylistPlan = Schemas["PlaylistPlanRead"];
export type RenderedVideo = Schemas["RenderedVideoRead"];
export type JobStep = Schemas["JobStepRead"];
export type JobCreate = Schemas["JobCreate"];
export type JobDecision = Schemas["JobDecision"]["decision"];

// OpenAPI describes the file as a string, so only that field (and a required link) is replaced.
export type EvidenceFileUpload = Omit<
  Schemas["Body_add_evidence_file_api_v1_tracks__track_id__evidence_files_post"],
  "file" | "reference"
> & { reference: string | null; file: File };

// Mirrors MAX_BYTES in ams_core.evidence_files.
export const MAX_EVIDENCE_FILE_BYTES = 10 * 1024 * 1024;
// Mirrors MAX_BYTES in app.services.audio_files.
export const MAX_AUDIO_FILE_BYTES = 50 * 1024 * 1024;

async function authHeaders(): Promise<Record<string, string>> {
  const { data } = await createClient().auth.getSession();
  const token = data.session?.access_token;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

const REQUEST_TIMEOUT_MS = 15_000;

// File transfers get a minute plus the time the file needs on a slow (256 kbit/s) link.
const TRANSFER_BASE_MS = 60_000;
const SLOWEST_BYTES_PER_MS = 32;
const transferTimeoutMs = (bytes: number) => TRANSFER_BASE_MS + bytes / SLOWEST_BYTES_PER_MS;

const unreachableError = () =>
  new ApiError(`Cannot reach the API at ${API_URL}. Check that it is running.`, 0);
const timeoutError = () => new ApiError("The API took too long to respond (timed out).", 0);

function parseRetryAfter(value: string | null): number | undefined {
  if (!value) return undefined;
  const seconds = Number(value);
  if (Number.isFinite(seconds) && seconds >= 0) return seconds * 1000;
  const date = Date.parse(value);
  return Number.isNaN(date) ? undefined : Math.max(0, date - Date.now());
}

type RequestOptions = {
  timeoutMs?: number; // defaults to REQUEST_TIMEOUT_MS
  as?: "json" | "blob"; // how to read a successful body
};

export async function request<T>(
  path: string,
  init?: RequestInit,
  options: RequestOptions = {},
): Promise<T> {
  // Read the session first. A failure here is a sign-in problem, not an outage.
  let auth: Record<string, string>;
  try {
    auth = await authHeaders();
  } catch {
    throw new ApiError("Your session could not be read. Sign in again.", 401);
  }

  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, options.timeoutMs ?? REQUEST_TIMEOUT_MS);

  // Keep a caller's own cancellation working: their abort cancels ours.
  const callerSignal = init?.signal ?? undefined;
  const onCallerAbort = () => controller.abort();
  if (callerSignal?.aborted) controller.abort();
  else callerSignal?.addEventListener("abort", onCallerAbort, { once: true });

  try {
    let res: Response;
    try {
      res = await fetch(`${API_URL}${path}`, {
        ...init,
        headers: {
          // A FormData body needs the browser to set the multipart boundary itself.
          ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
          ...auth,
          ...init?.headers,
        },
        cache: "no-store",
        signal: controller.signal,
      });
    } catch (error) {
      if (callerSignal?.aborted) throw error; // the caller cancelled: not an outage
      throw timedOut ? timeoutError() : unreachableError();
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
      throw new ApiError(message, res.status, blockers, parseRetryAfter(res.headers.get("Retry-After")));
    }

    try {
      return options.as === "blob" ? (await res.blob()) as T : (await res.json()) as T;
    } catch (error) {
      if (timedOut) throw timeoutError(); // the timer also covers reading the body
      throw error;
    }
  } finally {
    clearTimeout(timer);
    callerSignal?.removeEventListener("abort", onCallerAbort);
  }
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
  setTrackLength: (id: string, seconds: number) =>
    request<TrackDetail>(`/tracks/${id}`, json("PATCH", { duration_seconds: seconds })),
  listRemovedTracks: () => request<RemovedTrack[]>("/tracks/removed"),
  // Erasing the files can take a while when a track had several.
  removeTrack: (id: string, payload: TrackRemoval) =>
    request<RemovedTrack>(`/tracks/${id}/remove`, json("POST", payload), {
      timeoutMs: TRANSFER_BASE_MS,
    }),
  inspectAudio: (file: File) => {
    const form = new FormData();
    form.set("file", file, file.name);
    return request<AudioInspection>(
      "/tracks/inspect-audio",
      { method: "POST", body: form },
      { timeoutMs: transferTimeoutMs(file.size) },
    );
  },
  addAudio: (id: string, file: File) => {
    const form = new FormData();
    form.set("file", file, file.name);
    return request<TrackDetail>(
      `/tracks/${id}/audio`,
      { method: "POST", body: form },
      { timeoutMs: transferTimeoutMs(file.size) },
    );
  },
  getAudioCheck: (id: string, audioId: number) =>
    request<AudioCheckResult | null>(`/tracks/${id}/audio/${audioId}/check`),
  startAudioCheck: (id: string, audioId: number) =>
    // Longer than usual: the API asks storage for a link first.
    request<AudioCheckResult>(`/tracks/${id}/audio/${audioId}/check`, json("POST"), {
      timeoutMs: 45_000,
    }),
  getAudio: (id: string, audioId: number, sizeBytes: number) =>
    request<Blob>(`/tracks/${id}/audio/${audioId}`, undefined, {
      as: "blob",
      timeoutMs: transferTimeoutMs(sizeBytes),
    }),
  createTrack: (payload: TrackCreate) =>
    request<TrackSummary>("/tracks", json("POST", payload)),
  updateLicence: (id: string, scope: LicenceScope, payload: LicenceUpdate) =>
    request<TrackDetail>(`/tracks/${id}/licences/${scope}`, json("PUT", payload)),
  addEvidence: (id: string, payload: EvidenceCreate) =>
    request<TrackDetail>(`/tracks/${id}/evidence`, json("POST", payload)),
  addEvidenceFile: (id: string, input: EvidenceFileUpload) => {
    const form = new FormData();
    form.set("applies_to", input.applies_to);
    form.set("kind", input.kind);
    form.set("description", input.description);
    if (input.reference) form.set("reference", input.reference);
    form.set("file", input.file, input.file.name);
    return request<TrackDetail>(
      `/tracks/${id}/evidence/files`,
      { method: "POST", body: form },
      { timeoutMs: transferTimeoutMs(input.file.size) },
    );
  },
  downloadEvidenceFile: (
    id: string,
    evidenceId: Evidence["id"],
    sizeBytes: number = MAX_EVIDENCE_FILE_BYTES,
  ) =>
    request<Blob>(`/tracks/${id}/evidence/${evidenceId}/file`, undefined, {
      as: "blob",
      timeoutMs: transferTimeoutMs(sizeBytes),
    }),
  submitRights: (id: string) =>
    request<TrackDetail>(`/tracks/${id}/rights/submit`, json("POST")),
  decideRights: (
    id: string,
    decision: "APPROVED" | "REJECTED",
    comments: string | null,
    audioId: number | null,
  ) =>
    request<TrackDetail>(
      `/tracks/${id}/rights/decision`,
      json("POST", { decision, comments, audio_id: audioId }),
    ),
  revokeRights: (id: string, reason: string) =>
    request<TrackDetail>(`/tracks/${id}/rights/revoke`, json("POST", { reason })),

  listPlaylistTracks: (id: string) => request<PlaylistTrack[]>(`/playlists/${id}/tracks`),
  addPlaylistTrack: (id: string, trackId: string) =>
    request<PlaylistTrack[]>(`/playlists/${id}/tracks`, json("POST", { track_id: trackId })),
  removePlaylistTrack: (id: string, trackId: string) =>
    request<PlaylistTrack[]>(`/playlists/${id}/tracks/${trackId}`, json("DELETE")),
  getReadiness: (id: string) => request<Readiness>(`/playlists/${id}/render-readiness`),
  requestRender: (id: string, renderType: "PREVIEW" | "FINAL") =>
    // Longer than usual: the API asks storage for a link to every track first.
    request<RenderRequest>(
      `/playlists/${id}/render-requests`,
      json("POST", { render_type: renderType }),
      { timeoutMs: TRANSFER_BASE_MS },
    ),
  getRenderVideo: (id: string, requestId: string, sizeBytes: number) =>
    request<Blob>(`/playlists/${id}/render-requests/${requestId}/video`, undefined, {
      as: "blob",
      timeoutMs: transferTimeoutMs(sizeBytes),
    }),
  listRenders: (id: string) => request<RenderRequest[]>(`/playlists/${id}/render-requests`),

  listBackgrounds: (id: string) => request<PlaylistBackgrounds>(`/playlists/${id}/backgrounds`),
  addBackground: (id: string, input: BackgroundUpload) => {
    const form = new FormData();
    form.set("basis", input.basis);
    form.set("source_ref", input.source_ref);
    form.set("use_confirmed", String(input.use_confirmed));
    if (input.attribution_text) form.set("attribution_text", input.attribution_text);
    form.set("file", input.file, input.file.name);
    return request<PlaylistBackgrounds>(
      `/playlists/${id}/backgrounds`,
      { method: "POST", body: form },
      { timeoutMs: transferTimeoutMs(input.file.size) },
    );
  },
  decideBackground: (
    id: string,
    backgroundId: number,
    decision: BackgroundDecision,
    comments: string | null,
  ) =>
    request<PlaylistBackgrounds>(
      `/playlists/${id}/backgrounds/${backgroundId}/decision`,
      json("POST", { decision, comments }),
    ),
  // Erasing the videos that show it can take a while.
  removeBackground: (id: string, backgroundId: number) =>
    request<PlaylistBackgrounds>(
      `/playlists/${id}/backgrounds/${backgroundId}/remove`,
      json("POST"),
      { timeoutMs: TRANSFER_BASE_MS },
    ),
  getBackgroundFile: (id: string, backgroundId: number, sizeBytes: number) =>
    request<Blob>(`/playlists/${id}/backgrounds/${backgroundId}/file`, undefined, {
      as: "blob",
      timeoutMs: transferTimeoutMs(sizeBytes),
    }),

  listJobs: (playlistId: string) => request<Job[]>(`/playlists/${playlistId}/jobs`),
  createJob: (playlistId: string, payload: JobCreate, idempotencyKey: string) =>
    request<Job>(`/playlists/${playlistId}/jobs`, {
      ...json("POST", payload),
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  decideJob: (id: string, decision: JobDecision) =>
    request<Job>(`/jobs/${id}/decision`, json("POST", { decision })),
  cancelJob: (id: string) => request<Job>(`/jobs/${id}/cancel`, json("POST")),
  retryJob: (id: string) => request<Job>(`/jobs/${id}/retry`, json("POST")),
};