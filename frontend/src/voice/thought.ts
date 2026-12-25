import { useCallback, useEffect, useState } from "react";

export type Kind = "voice" | "photo" | "text";

/** What anyone who opens a thought can see. The same names as the backend's answer. */
export interface ThoughtView {
  kind: Kind;
  voice_url: string | null;
  duration_ms: number | null;
  photo_url: string | null;
  words: string | null;
  words_language: string | null;
  translation: string | null;
  listener_language: string | null;
  read_aloud_url: string | null;
  words_state: "pending" | "ready" | "partial" | "failed";
}

const CHECK_EVERY_MS = 1500;
const STOP_CHECKING_AFTER = 40;

interface LiveThought<T> {
  thought: T;
  setThought: (thought: T) => void;
  /** Gets new links to the files, for when the old ones have expired. */
  renew: () => Promise<T>;
}

/** Follows a thought while its words are being written. `load` must keep its identity. */
export function useLiveThought<T extends ThoughtView>(
  initial: T,
  load: () => Promise<T>,
): LiveThought<T> {
  const [thought, setThought] = useState(initial);
  const [checks, setChecks] = useState(0);
  const isPending = thought.words_state === "pending";

  useEffect(() => {
    if (!isPending || checks >= STOP_CHECKING_AFTER) return;
    let isCurrent = true;
    const timer = window.setTimeout(async () => {
      const fresh = await load().catch(() => null);
      if (!isCurrent) return;
      if (fresh) setThought((old) => keepLinks(old, fresh));
      setChecks((count) => count + 1);
    }, CHECK_EVERY_MS);
    return () => {
      isCurrent = false;
      window.clearTimeout(timer);
    };
  }, [isPending, checks, load]);

  const change = useCallback((next: T) => {
    setChecks(0);
    setThought((old) => keepLinks(old, next));
  }, []);

  return { thought, setThought: change, renew: load };
}

/**
 * Every answer signs its links again. Keeping the old link to the same file means a voice
 * that is playing is not cut off when the written words arrive.
 */
export function keepLinks<T extends ThoughtView>(old: T, fresh: T): T {
  const keep = (before: string | null, after: string | null) =>
    before && after && before.split("?")[0] === after.split("?")[0] ? before : after;
  return {
    ...fresh,
    voice_url: keep(old.voice_url, fresh.voice_url),
    photo_url: keep(old.photo_url, fresh.photo_url),
    read_aloud_url: keep(old.read_aloud_url, fresh.read_aloud_url),
  };
}
