import { useState } from "react";
import { useWords } from "../../voice/words";
import { type Thought, tryWordsAgain } from "./api";

interface RetryWordsProps {
  thought: Thought;
  /** What is still fine without the written words. */
  note: string;
  onRetried: (thought: Thought) => void;
}

/** Offers another try when the written words failed, or their job was lost to a restart. */
export function RetryWords({ thought, note, onRetried }: RetryWordsProps) {
  const words = useWords();
  const [state, setState] = useState<"ready" | "trying" | "failed">("ready");
  if (!thought.can_retry) return null;

  async function tryAgain() {
    setState("trying");
    try {
      onRetried(await tryWordsAgain(thought.id));
      setState("ready");
    } catch {
      setState("failed");
    }
  }

  return (
    <div className="stack">
      <p className="note" role="status">
        {note}
      </p>
      <button
        type="button"
        className="button button--quiet"
        disabled={state === "trying"}
        onClick={() => void tryAgain()}
      >
        {words.sent.tryAgain}
      </button>
      {state === "failed" && (
        <p className="note note--problem" role="alert">
          {words.compose.failed}
        </p>
      )}
    </div>
  );
}
