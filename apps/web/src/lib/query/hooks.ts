import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ApiError, type Playlist, type PlaylistCreate } from "@/lib/api";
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