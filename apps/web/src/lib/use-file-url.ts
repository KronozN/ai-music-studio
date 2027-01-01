import { useEffect, useLayoutEffect, useRef, useState } from "react";

/** An address for a file held in memory, for an audio or video player. */
export function useFileUrl(load: () => Promise<Blob>) {
  const [url, setUrl] = useState<string | null>(null);
  const visible = useRef(false);

  // Next keeps a page's state after you leave it but runs these cleanups, so stop the player and
  // forget the file: coming back then offers the button again instead of a dead player.
  useLayoutEffect(() => {
    visible.current = true;
    return () => {
      visible.current = false;
      setUrl(null);
    };
  }, []);
  useEffect(() => {
    if (url) return () => URL.revokeObjectURL(url);
  }, [url]);

  async function open() {
    try {
      const blob = await load();
      if (visible.current) setUrl(URL.createObjectURL(blob));
    } catch {
      // The caller shows the failure from its own mutation.
    }
  }

  return { url, open };
}
