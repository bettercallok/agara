import { useState } from "react";
import { HttpError } from "../../voice/http";
import { Recorder } from "../../voice/Recorder";
import { useWords } from "../../voice/words";
import type { Chat } from "./useChat";

interface ComposerProps {
  line: string;
  onLine: (line: string) => void;
  isBusy: boolean;
  onSay: Chat["say"];
}

/** Type it, or say it. */
export function Composer({ line, onLine, isBusy, onSay }: ComposerProps) {
  const words = useWords();
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function say(fields: Record<string, string>, shown: string, file?: Blob) {
    setProblem(null);
    try {
      await onSay(fields, shown, file);
      onLine("");
      setIsSpeaking(false);
    } catch (error) {
      setProblem((error instanceof HttpError && error.message) || words.chat.failed);
    }
  }

  return (
    <section className="composer">
      {problem && (
        <p className="note note--problem" role="alert">
          {problem}
        </p>
      )}
      {isSpeaking ? (
        <>
          <Recorder
            sendLabel={isBusy ? words.chat.thinking : words.chat.send}
            isSending={isBusy}
            onSend={({ blob, durationMs }) =>
              void say({ duration_ms: String(durationMs) }, words.chat.yourNote, blob)
            }
          />
          <button
            type="button"
            className="button button--plain"
            disabled={isBusy}
            onClick={() => setIsSpeaking(false)}
          >
            {words.chat.type}
          </button>
        </>
      ) : (
        <form
          className="composer__line"
          onSubmit={(event) => {
            event.preventDefault();
            if (line.trim()) void say({ words: line }, line);
          }}
        >
          <input
            className="composer__input"
            aria-label={words.chat.message}
            placeholder={words.chat.placeholder}
            value={line}
            maxLength={800}
            disabled={isBusy}
            onChange={(event) => onLine(event.target.value)}
          />
          {/* One button in one place, as in WhatsApp: speak, or send what is written. */}
          {line.trim() ? (
            <button className="button button--main composer__button" disabled={isBusy}>
              {words.chat.send}
            </button>
          ) : (
            <button
              type="button"
              className="button button--main composer__button"
              disabled={isBusy}
              onClick={() => setIsSpeaking(true)}
            >
              <MicrophoneIcon />
              <span className="sr-only">{words.chat.speak}</span>
            </button>
          )}
        </form>
      )}
    </section>
  );
}

const MicrophoneIcon = () => (
  <svg className="composer__icon" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <rect x="8.5" y="2.5" width="7" height="12" rx="3.5" />
    <path d="M5 11a1 1 0 0 1 2 0 5 5 0 0 0 10 0 1 1 0 1 1 2 0 7 7 0 0 1-6 6.93V20h2.5a1 1 0 1 1 0 2h-7a1 1 0 1 1 0-2H11v-2.07A7 7 0 0 1 5 11Z" />
  </svg>
);
