import { useState } from "react";
import { useWords } from "../../voice/words";
import { sharePhone } from "./api";

interface SharePhoneProps {
  thoughtId: string;
  name: string;
  phone: string;
}

/** Puts a Call button on the page this link opens. Off until the sender ticks it. */
export function SharePhone({ thoughtId, name, phone }: SharePhoneProps) {
  const words = useWords();
  const [isShared, setIsShared] = useState(false);
  const [state, setState] = useState<"ready" | "saving" | "failed">("ready");

  async function choose(next: boolean) {
    setState("saving");
    try {
      await sharePhone(thoughtId, next);
      setIsShared(next);
      setState("ready");
    } catch {
      setState("failed");
    }
  }

  return (
    <div className="stack">
      <label className="tick">
        <input
          type="checkbox"
          checked={isShared}
          disabled={state === "saving"}
          onChange={(event) => void choose(event.target.checked)}
        />
        <span>
          {words.sent.letCall(name)}
          <span className="tick__note">{words.sent.letCallNote(phone)}</span>
        </span>
      </label>
      {state === "failed" && (
        <p className="note note--problem" role="alert">
          {words.compose.failed}
        </p>
      )}
    </div>
  );
}
