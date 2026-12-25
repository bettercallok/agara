import { useEffect, useRef, useState } from "react";
import { useWords } from "./words";

interface PlayerProps {
  src: string;
  label: string;
  /** Known length. Recordings made in a browser often don't carry one. */
  durationMs?: number | null;
  look?: "main" | "quiet";
  /** Links to audio last 10 minutes. This fetches a new one, for someone who comes back later. */
  renew?: () => Promise<string | null>;
}

let playing: HTMLAudioElement | null = null;

/** One large button that plays a voice. Starting one stops any other. */
export function Player({ src, label, durationMs, look = "main", renew }: PlayerProps) {
  const words = useWords();
  const audio = useRef<HTMLAudioElement>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [hasFailed, setHasFailed] = useState(false);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    const element = audio.current;
    return () => element?.pause();
  }, []);

  async function play(element: HTMLAudioElement) {
    if (playing !== element) playing?.pause();
    playing = element;
    setHasFailed(false);
    try {
      await element.play();
    } catch (error) {
      if (isInterruption(error)) return;
      const fresh = await renew?.().catch(() => null);
      if (!fresh) {
        setHasFailed(true);
        return;
      }
      element.src = fresh;
      await element.play().catch((again: unknown) => setHasFailed(!isInterruption(again)));
    }
  }

  function toggle() {
    const element = audio.current;
    if (!element) return;
    if (isPlaying) element.pause();
    else void play(element);
  }

  function showProgress(element: HTMLAudioElement) {
    const length = durationMs ? durationMs / 1000 : element.duration;
    setProgress(Number.isFinite(length) && length > 0 ? element.currentTime / length : 0);
  }

  return (
    <div className={`player player--${look}`}>
      <button type="button" className="player__button" onClick={toggle}>
        <span className="player__icon" aria-hidden="true">
          {isPlaying ? <PauseIcon /> : <PlayIcon />}
        </span>
        <span className="player__label">{label}</span>
        <span className="sr-only">{isPlaying ? words.player.pause : words.player.play}</span>
        {durationMs ? <span className="player__time">{formatSeconds(durationMs / 1000)}</span> : null}
        <span
          className="player__progress"
          style={{ transform: `scaleX(${Math.min(progress, 1)})` }}
          aria-hidden="true"
        />
      </button>
      {hasFailed && (
        <p className="note note--problem" role="alert">
          {words.player.failed}
        </p>
      )}
      <audio
        ref={audio}
        src={src}
        preload="auto"
        onPlay={() => setIsPlaying(true)}
        onPause={() => setIsPlaying(false)}
        onEnded={() => {
          setIsPlaying(false);
          setProgress(0);
        }}
        onTimeUpdate={(event) => showProgress(event.currentTarget)}
      />
    </div>
  );
}

/** Pausing before playback begins rejects play(), and that is not a problem. */
function isInterruption(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

export function formatSeconds(seconds: number): string {
  const whole = Math.max(0, Math.round(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

const PlayIcon = () => (
  <svg viewBox="0 0 24 24" fill="currentColor">
    <path d="M8 5.2v13.6a.8.8 0 0 0 1.2.7l10.9-6.8a.8.8 0 0 0 0-1.4L9.2 4.5a.8.8 0 0 0-1.2.7Z" />
  </svg>
);

const PauseIcon = () => (
  <svg viewBox="0 0 24 24" fill="currentColor">
    <rect x="6" y="5" width="4.2" height="14" rx="1.2" />
    <rect x="13.8" y="5" width="4.2" height="14" rx="1.2" />
  </svg>
);
