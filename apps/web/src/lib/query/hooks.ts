import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type ApiError,
  type Evidence,
  type EvidenceCreate,
  type EvidenceFileUpload,
  type LicenceScope,
  type LicenceUpdate,
  type Me,
  type Playlist,
  type PlaylistCreate,
  type TrackCreate,
  type TrackDetail,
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

export function useCreateTrack() {
  const queryClient = useQueryClient();
  return useMutation<TrackSummary, ApiError, TrackCreate>({
    mutationFn: (payload) => api.createTrack(payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.tracks }),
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
  useTrackMutation<{ decision: "APPROVED" | "REJECTED"; comments: string | null }>(
    id,
    ({ decision, comments }) => api.decideRights(id, decision, comments),
  );

export const useRevokeRights = (id: string) =>
  useTrackMutation<string>(id, (reason) => api.revokeRights(id, reason));