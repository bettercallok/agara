import { useEffect, useMemo, useState } from "react";
import { formatSeconds, Player } from "./Player";
import { MAX_SECONDS, type Recording, useRecorder } from "./useRecorder";
import { useWords } from "./words";

interface RecorderProps {
  sendLabel: string;
  isSending: boolean;
  onSend: (recording: Recording) => void;
}

/** Record, listen back, then send. Nothing leaves the phone before the last tap. */
export function Recorder({ sendLabel, isSending, onSend }: RecorderProps) {
  const words = useWords().recorder;
  const [recording, setRecording] = useState<Recording | null>(null);
  const { state, seconds, start, stop } = useRecorder(setRecording);

  if (recording) {
    return (
      <div className="recorder">
        <Preview recording={recording} label={words.yours} />
        <button
          type="button"
          className="button button--main"
          disabled={isSending}
          onClick={() => onSend(recording)}
        >
          {sendLabel}
        </button>
        <button
          type="button"
          className="button button--plain"
          disabled={isSending}
          onClick={() => setRecording(null)}
        >
          {words.again}
        </button>
      </div>
    );
  }

  if (state === "unsupported" || state === "blocked") {
    return (
      <div className="recorder">
        <p className="note note--problem" role="alert">
          {words[state]}
        </p>
        {state === "blocked" && (
          <button type="button" className="button button--quiet" onClick={() => void start()}>
            {words.start}
          </button>
        )}
      </div>
    );
  }

  const isRecording = state === "recording";
  return (
    <div className="recorder">
      <button
        type="button"
        className={`record-button${isRecording ? " record-button--on" : ""}`}
        disabled={state === "asking"}
        onClick={isRecording ? stop : () => void start()}
      >
        <span className="record-button__shape" aria-hidden="true" />
        <span className="sr-only">{isRecording ? words.stop : words.start}</span>
      </button>
      <p className="recorder__status" role="status">
        {isRecording ? words.listening : state === "asking" ? words.asking : words.start}
      </p>
      <p className="recorder__time" aria-hidden="true">
        {formatSeconds(isRecording ? seconds : 0)} / {formatSeconds(MAX_SECONDS)}
      </p>
    </div>
  );
}

function Preview({ recording, label }: { recording: Recording; label: string }) {
  const url = useMemo(() => URL.createObjectURL(recording.blob), [recording.blob]);
  useEffect(() => () => URL.revokeObjectURL(url), [url]);
  return <Player src={url} label={label} durationMs={recording.durationMs} look="quiet" />;
}
