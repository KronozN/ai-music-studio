import { Button } from "@/components/ui/button";
import { formatLength } from "@/features/tracks/length";
import type { RenderedVideo } from "@/lib/api";
import { formatSize } from "@/lib/format-size";
import { useLoadVideo } from "@/lib/query/hooks";
import { useFileUrl } from "@/lib/use-file-url";

const seconds = (ms: number) => Math.floor(ms / 1000);

export function VideoPreview({
  playlistId,
  video,
  waiting,
}: {
  playlistId: string;
  video: RenderedVideo;
  waiting: boolean; // true while the preview can still be approved
}) {
  const load = useLoadVideo(playlistId, video);
  const { url, open } = useFileUrl(load.mutateAsync);

  return (
    <div className="mt-3 space-y-2 rounded-lg border border-neutral-700 p-3">
      <p className="text-xs text-neutral-400">
        {formatLength(seconds(video.duration_ms))} · {formatSize(video.size_bytes)} · low quality,
        for checking only
      </p>
      {url ? (
        <video controls src={url} aria-label="Preview video" className="w-full rounded" />
      ) : (
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={load.isPending}
          onClick={() => void open()}
        >
          {load.isPending ? "Loading…" : "Watch preview"}
        </Button>
      )}
      {load.error && (
        <p role="alert" className="text-xs text-red-400">
          {load.error.message}
        </p>
      )}
      <ol aria-label="Tracks in this video" className="space-y-1 text-xs">
        {video.chapters.map((chapter) => (
          <li key={chapter.start_ms}>
            <span className="text-neutral-400">{formatLength(seconds(chapter.start_ms))}</span>{" "}
            {chapter.title}
          </li>
        ))}
      </ol>
      {waiting && (
        <p className="text-xs text-neutral-400">
          Approving records that you are happy with this preview. Nothing is published.
        </p>
      )}
    </div>
  );
}
