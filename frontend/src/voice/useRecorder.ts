import { useCallback, useEffect, useRef, useState } from "react";

/** Saaras takes up to 30 seconds in one call, so a thought is never longer than that. */
export const MAX_SECONDS = 30;

// AAC first: every phone can play it. WebM is the fallback for browsers that only record that.
const FORMATS = ["audio/mp4;codecs=mp4a.40.2", "audio/webm;codecs=opus", "audio/webm", "audio/mp4"];

export interface Recording {
  blob: Blob;
  durationMs: number;
}

export type RecorderState = "idle" | "asking" | "recording" | "blocked" | "unsupported";

export interface Recorder {
  state: RecorderState;
  seconds: number;
  start: () => Promise<void>;
  stop: () => void;
}

export function useRecorder(onDone: (recording: Recording) => void): Recorder {
  const [state, setState] = useState<RecorderState>(isSupported() ? "idle" : "unsupported");
  const [seconds, setSeconds] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const isMounted = useRef(true);
  const done = useRef(onDone);
  useEffect(() => {
    done.current = onDone;
  });

  const stop = useCallback(() => {
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
      stop();
    };
  }, [stop]);

  useEffect(() => {
    if (state !== "recording") return;
    const startedAt = performance.now();
    const timer = window.setInterval(() => {
      const passed = (performance.now() - startedAt) / 1000;
      setSeconds(Math.min(passed, MAX_SECONDS));
      if (passed >= MAX_SECONDS) stop();
    }, 100);
    return () => window.clearInterval(timer);
  }, [state, stop]);

  const start = useCallback(async () => {
    setState("asking");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
    } catch {
      if (isMounted.current) setState("blocked");
      return;
    }
    // They may have left while the browser was asking. The microphone must not stay on.
    if (!isMounted.current) {
      turnOff(stream);
      return;
    }

    const mimeType = FORMATS.find((format) => MediaRecorder.isTypeSupported(format));
    const active = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 48_000 });
    const parts: Blob[] = [];
    let startedAt = performance.now();
    active.onstart = () => {
      startedAt = performance.now();
    };
    active.ondataavailable = (event) => {
      if (event.data.size > 0) parts.push(event.data);
    };
    active.onstop = () => {
      turnOff(stream);
      recorder.current = null;
      if (!isMounted.current) return;
      setState("idle");
      const durationMs = Math.min(performance.now() - startedAt, MAX_SECONDS * 1000);
      if (parts.length > 0) {
        const blob = new Blob(parts, { type: active.mimeType });
        done.current({ blob, durationMs: Math.max(1, Math.round(durationMs)) });
      }
    };
    recorder.current = active;
    setSeconds(0);
    active.start();
    setState("recording");
  }, []);

  return { state, seconds, start, stop };
}

function turnOff(stream: MediaStream): void {
  for (const track of stream.getTracks()) track.stop();
}

function isSupported(): boolean {
  return typeof MediaRecorder !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia);
}
