const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
    cache: "no-store",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body.detail)) {
        message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
      }
    } catch {
      /* keep the default message */
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<{ status: string }>("/health/ready"),
  listPlaylists: () => request<Playlist[]>("/playlists"),
  createPlaylist: (payload: PlaylistCreate) =>
    request<Playlist>("/playlists", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};