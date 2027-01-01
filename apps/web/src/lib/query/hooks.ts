import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type ApiError,
  type AudioCheckResult,
  type AudioInspection,
  type Evidence,
  type EvidenceCreate,
  type EvidenceFileUpload,
  type Job,
  type JobCreate,
  type JobDecision,
  type LicenceScope,
  type LicenceUpdate,
  type Me,
  type Playlist,
  type PlaylistCreate,
  type PlaylistTrack,
  type Readiness,
  type RemovedTrack,
  type Background,
  type BackgroundDecision,
  type BackgroundUpload,
  type PlaylistBackgrounds,
  type RenderedVideo,
  type RenderRequest,
  type TrackAudio,
  type TrackCreate,
  type TrackDetail,
  type TrackRemoval,
  type TrackSummary,
} from "@/lib/api";
import { saveBlob } from "@/lib/download";
import { queryKeys } from "@/lib/query/keys";

export function usePlaylists() {
  return useQuery<Playlist[], ApiError>({
    queryKey: queryKeys.playlists,
    queryFn: () => api.listPlaylists(),
  });
}

export function useCreatePlaylist() {
  const queryClient = useQueryClient();
  return useMutation<Playlist, ApiError, PlaylistCreate>({
    mutationFn: (payload) => api.createPlaylist(payload),
    // Returning the promise keeps the mutation pending until the list has refreshed.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.playlists }),
  });
}

export function usePlaylist(id: string) {
  return useQuery<Playlist, ApiError>({
    queryKey: queryKeys.playlist(id),
    queryFn: () => api.getPlaylist(id),
  });
}

// The next three depend on rights that change on other pages, so opening the page always refreshes
// them.
export function usePlaylistTracks(id: string) {
  return useQuery<PlaylistTrack[], ApiError>({
    queryKey: queryKeys.playlistTracks(id),
    queryFn: () => api.listPlaylistTracks(id),
    staleTime: 0,
  });
}

export function useReadiness(id: string) {
  return useQuery<Readiness, ApiError>({
    queryKey: queryKeys.readiness(id),
    queryFn: () => api.getReadiness(id),
    staleTime: 0,
  });
}

export function useRenders(id: string) {
  return useQuery<RenderRequest[], ApiError>({
    queryKey: queryKeys.renders(id),
    queryFn: () => api.listRenders(id),
    staleTime: 0,
  });
}

/** Any change to a playlist can affect its tracks, readiness and renders, so refresh them all. */
function usePlaylistMutation<TVariables>(
  id: string,
  mutationFn: (variables: TVariables) => Promise<unknown>,
) {
  const queryClient = useQueryClient();
  return useMutation<unknown, ApiError, TVariables>({
    mutationFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.playlist(id) }),
  });
}

export const useAddPlaylistTrack = (id: string) =>
  usePlaylistMutation<string>(id, (trackId) => api.addPlaylistTrack(id, trackId));

export const useRemovePlaylistTrack = (id: string) =>
  usePlaylistMutation<string>(id, (trackId) => api.removePlaylistTrack(id, trackId));

export function useRequestPreview(id: string) {
  const queryClient = useQueryClient();
  return useMutation<RenderRequest, ApiError, void>({
    mutationFn: () => api.requestRender(id, "PREVIEW"),
    // On an error too: the usual cause is that the playlist or its tracks have changed.
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.playlist(id) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.jobs(id) }),
      ]),
  });
}

export function useBackgrounds(id: string) {
  return useQuery<PlaylistBackgrounds, ApiError>({
    queryKey: queryKeys.backgrounds(id),
    queryFn: () => api.listBackgrounds(id),
  });
}

function useBackgroundMutation<V>(
  id: string,
  mutationFn: (variables: V) => Promise<PlaylistBackgrounds>,
) {
  const queryClient = useQueryClient();
  return useMutation<PlaylistBackgrounds, ApiError, V>({
    mutationFn,
    // The picture also decides whether a video can be made, and which ones can be watched.
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.playlist(id) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.jobs(id) }),
      ]),
  });
}

export const useAddBackground = (id: string) =>
  useBackgroundMutation(id, (input: BackgroundUpload) => api.addBackground(id, input));

export const useDecideBackground = (id: string) =>
  useBackgroundMutation(
    id,
    (v: { backgroundId: number; decision: BackgroundDecision; comments: string | null }) =>
      api.decideBackground(id, v.backgroundId, v.decision, v.comments),
  );

export const useRemoveBackground = (id: string) =>
  useBackgroundMutation(id, (backgroundId: number) => api.removeBackground(id, backgroundId));

export function useLoadBackground(playlistId: string, picture: Background) {
  return useMutation<Blob, ApiError, void>({
    mutationFn: () => api.getBackgroundFile(playlistId, picture.id, picture.size_bytes),
    gcTime: 0, // the page keeps its own copy
  });
}

/** Fetches the video only when someone wants to watch: it can be 50 MB. */
export function useLoadVideo(playlistId: string, video: RenderedVideo) {
  return useMutation<Blob, ApiError, void>({
    mutationFn: () => api.getRenderVideo(playlistId, video.render_request_id, video.size_bytes),
    gcTime: 0, // the player keeps its own copy
  });
}

/** How long to wait before asking again: soon while a worker is busy, slowly while a person
 *  decides, and never once every job is finished (ADR-0012). */
export function jobsPollInterval(jobs: Job[] | undefined): number | false {
  const has = (...statuses: Job["status"][]) => jobs?.some((j) => statuses.includes(j.status));
  if (has("PENDING", "PROCESSING", "APPROVED")) return 2_000;
  if (has("PENDING_REVIEW")) return 15_000;
  return false;
}

const appliedPlans = (jobs: Job[] = []) =>
  jobs.filter((j) => j.kind === "PLAYLIST_PLAN" && j.status === "COMPLETED").map((j) => j.id);

export function useJobs(playlistId: string) {
  const queryClient = useQueryClient();
  const queryKey = queryKeys.jobs(playlistId);
  return useQuery<Job[], ApiError>({
    queryKey,
    queryFn: async () => {
      const jobs = await api.listJobs(playlistId);
      const before = queryClient.getQueryData<Job[]>(queryKey);
      const known = appliedPlans(before);
      if (before && appliedPlans(jobs).some((id) => !known.includes(id))) {
        // The worker has just changed the playlist, so show its new tracks.
        void queryClient.invalidateQueries({ queryKey: queryKeys.playlist(playlistId) });
      }
      return jobs;
    },
    staleTime: 0,
    refetchInterval: (query) => jobsPollInterval(query.state.data),
  });
}

function useJobMutation<TVariables>(
  playlistId: string,
  mutationFn: (variables: TVariables) => Promise<Job>,
) {
  const queryClient = useQueryClient();
  const queryKey = queryKeys.jobs(playlistId);
  return useMutation<Job, ApiError, TVariables>({
    mutationFn,
    onSuccess: async (job) => {
      // An older poll still in flight must not overwrite this newer result.
      await queryClient.cancelQueries({ queryKey });
      queryClient.setQueryData<Job[]>(queryKey, (jobs = []) =>
        jobs.some((j) => j.id === job.id)
          ? jobs.map((j) => (j.id === job.id ? job : j))
          : [job, ...jobs],
      );
    },
    // The usual cause is that the job has moved on, so show where it is now.
    onError: () => queryClient.invalidateQueries({ queryKey }),
  });
}

export const useCreateJob = (playlistId: string) =>
  useJobMutation<{ payload: JobCreate; idempotencyKey: string }>(
    playlistId,
    ({ payload, idempotencyKey }) => api.createJob(playlistId, payload, idempotencyKey),
  );

export type JobAction = JobDecision | "CANCEL" | "RETRY";

export const useJobAction = (playlistId: string, jobId: string) =>
  useJobMutation<JobAction>(playlistId, (action) => {
    if (action === "CANCEL") return api.cancelJob(jobId);
    if (action === "RETRY") return api.retryJob(jobId);
    return api.decideJob(jobId, action);
  });

export function useApiHealth() {
  return useQuery<{ status: string }, ApiError>({
    queryKey: queryKeys.health,
    queryFn: () => api.health(),
    retry: false, // the dashboard wants a quick answer, not a retry loop
    staleTime: 0, // always check the API when the dashboard opens
  });
}

export function useMe() {
  return useQuery<Me, ApiError>({
    queryKey: queryKeys.me,
    queryFn: () => api.me(),
  });
}

export function useTracks() {
  return useQuery<TrackSummary[], ApiError>({
    queryKey: queryKeys.tracks,
    queryFn: () => api.listTracks(),
  });
}

export function useTrack(id: string) {
  return useQuery<TrackDetail, ApiError>({
    queryKey: queryKeys.track(id),
    queryFn: () => api.getTrack(id),
  });
}

export type NewTrack = { payload: TrackCreate; file: File | null };
export type CreatedTrack = { track: TrackSummary; audioError: string | null };

/** Adds the track, then its audio. If only the audio fails, the track is still there to fix. */
export function useCreateTrack() {
  const queryClient = useQueryClient();
  return useMutation<CreatedTrack, ApiError, NewTrack>({
    mutationFn: async ({ payload, file }) => {
      const track = await api.createTrack(payload);
      if (!file) return { track, audioError: null };
      try {
        await api.addAudio(track.id, file);
        return { track, audioError: null };
      } catch (error) {
        return { track, audioError: error instanceof Error ? error.message : "Unknown error" };
      }
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.tracks }),
  });
}

/** Reads a file's length and tags to fill in the form. The API stores nothing. */
export function useInspectAudio() {
  return useMutation<AudioInspection, ApiError, File>({
    mutationFn: (file) => api.inspectAudio(file),
  });
}

export function useRemovedTracks() {
  return useQuery<RemovedTrack[], ApiError>({
    queryKey: queryKeys.removedTracks,
    queryFn: () => api.listRemovedTracks(),
  });
}

export function useRemoveTrack() {
  const queryClient = useQueryClient();
  return useMutation<RemovedTrack, ApiError, { id: string; payload: TrackRemoval }>({
    mutationFn: ({ id, payload }) => api.removeTrack(id, payload),
    onSuccess: async (_removed, { id }) => {
      // Forget the track instead of refreshing it: the API now answers 404 for it.
      await queryClient.cancelQueries({ queryKey: queryKeys.track(id), exact: true });
      queryClient.removeQueries({ queryKey: queryKeys.track(id), exact: true });
      // Other tracks may have listed this one as using the same recording.
      void queryClient.invalidateQueries({ queryKey: queryKeys.tracks });
      void queryClient.invalidateQueries({ queryKey: queryKeys.removedTracks });
      void queryClient.invalidateQueries({ queryKey: queryKeys.playlists });
    },
  });
}

/**
 * Every rights action returns the full track. Write it into the cache so the page updates
 * without a second request, and refresh the list because its status badge may have changed.
 */
function useTrackMutation<TVariables>(
  id: string,
  mutationFn: (variables: TVariables) => Promise<TrackDetail>,
) {
  const queryClient = useQueryClient();
  return useMutation<TrackDetail, ApiError, TVariables>({
    mutationKey: queryKeys.trackMutation(id),
    mutationFn,
    onSuccess: async (track) => {
      // An older refetch still in flight must not overwrite this newer result.
      await queryClient.cancelQueries({ queryKey: queryKeys.track(id), exact: true });
      queryClient.setQueryData(queryKeys.track(id), track);
      return queryClient.invalidateQueries({ queryKey: queryKeys.tracks, exact: true });
    },
    onError: (error) => {
      // 409 means the track has changed since it was loaded, so show how it is now.
      if (error.status !== 409) return;
      return queryClient.invalidateQueries({ queryKey: queryKeys.track(id), exact: true });
    },
  });
}

/** Lengths also show in playlists and decide what can be planned, so refresh those too. */
export function useSetTrackLength(id: string) {
  const queryClient = useQueryClient();
  return useMutation<TrackDetail, ApiError, number>({
    mutationFn: (seconds) => api.setTrackLength(id, seconds),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.tracks }),
        queryClient.invalidateQueries({ queryKey: queryKeys.playlists }),
      ]),
  });
}

/** True while any rights action on this track is running, from any form on the page. */
export function useTrackBusy(id: string) {
  return useIsMutating({ mutationKey: queryKeys.trackMutation(id) }) > 0;
}

export const useUpdateLicence = (id: string) =>
  useTrackMutation<{ scope: LicenceScope; payload: LicenceUpdate }>(id, ({ scope, payload }) =>
    api.updateLicence(id, scope, payload),
  );

export const useAddEvidence = (id: string) =>
  useTrackMutation<EvidenceCreate>(id, (payload) => api.addEvidence(id, payload));

export const useAddEvidenceFile = (id: string) =>
  useTrackMutation<EvidenceFileUpload>(id, (input) => api.addEvidenceFile(id, input));

export const useAddAudio = (id: string) =>
  useTrackMutation<File>(id, (file) => api.addAudio(id, file));

export const isChecking = (check: AudioCheckResult | null | undefined) =>
  check?.status === "PENDING" || check?.status === "PROCESSING";

export const audioCheckPollInterval = (check: AudioCheckResult | null | undefined) =>
  isChecking(check) ? 2_000 : false;

/** The check of one file, so a new file never shows the old file's result. */
export function useAudioCheck(trackId: string, audioId: number) {
  return useQuery<AudioCheckResult | null, ApiError>({
    queryKey: queryKeys.audioCheck(trackId, audioId),
    queryFn: () => api.getAudioCheck(trackId, audioId),
    staleTime: 0,
    refetchInterval: (query) => audioCheckPollInterval(query.state.data),
  });
}

export function useStartAudioCheck(trackId: string, audioId: number) {
  const queryClient = useQueryClient();
  const queryKey = queryKeys.audioCheck(trackId, audioId);
  return useMutation<AudioCheckResult, ApiError, void>({
    mutationFn: () => api.startAudioCheck(trackId, audioId),
    onSuccess: async (check) => {
      await queryClient.cancelQueries({ queryKey }); // an older answer must not replace this one
      queryClient.setQueryData(queryKey, check);
    },
    onError: (error) => {
      // 409: the audio was replaced or removed, so show the track as it is now.
      if (error.status !== 409) return;
      return queryClient.invalidateQueries({ queryKey: queryKeys.track(trackId), exact: true });
    },
  });
}

/** Fetches the audio only when someone wants to listen: a file can be 50 MB. */
export function useLoadAudio(trackId: string, audio: TrackAudio) {
  return useMutation<Blob, ApiError, void>({
    mutationFn: () => api.getAudio(trackId, audio.id, audio.size_bytes),
    gcTime: 0, // the player keeps its own copy
  });
}

/** Saves the file to the person's device. It changes nothing on the track, so it never locks it. */
export function useDownloadEvidenceFile(trackId: string) {
  return useMutation<void, ApiError, Evidence>({
    mutationFn: async (item) => {
      const blob = await api.downloadEvidenceFile(trackId, item.id, item.size_bytes ?? undefined);
      saveBlob(blob, item.file_name ?? "evidence");
    },
  });
}

export const useSubmitRights = (id: string) =>
  useTrackMutation<void>(id, () => api.submitRights(id));

export const useDecideRights = (id: string) =>
  useTrackMutation<{
    decision: "APPROVED" | "REJECTED";
    comments: string | null;
    audioId: number | null;
  }>(id, ({ decision, comments, audioId }) => api.decideRights(id, decision, comments, audioId));

export const useRevokeRights = (id: string) =>
  useTrackMutation<string>(id, (reason) => api.revokeRights(id, reason));