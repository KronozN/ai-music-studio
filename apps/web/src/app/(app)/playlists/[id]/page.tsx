import { PlaylistDetail } from "@/features/playlists/playlist-detail";

export default async function PlaylistDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  // The key gives each playlist its own state when moving from one to another.
  return <PlaylistDetail key={id} playlistId={id} />;
}
