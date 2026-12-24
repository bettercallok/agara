import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../../api/client";

/**
 * Moment screen — the "did you two talk?" prompt (SRS flow A, step 5).
 * Yes: PATCH /calls/{id} with talked=true. Then prompt "anything to
 * remember?" (that part lives in Vaishnavi's memories feature; this screen
 * only records the yes/no).
 * No: PATCH with talked=false and bounce the user to the "couldn't talk"
 * draft (Om's guest/message pipeline — stubbed as a toast for Day 1).
 */
export function MomentScreen() {
  const { callId } = useParams<{ callId: string }>();
  const navigate = useNavigate();
  const [state, setState] = useState<"ask" | "saving" | "done" | "missed">("ask");
  const [error, setError] = useState<string | null>(null);

  async function answer(talked: boolean) {
    if (!callId) return;
    setState("saving");
    try {
      await api.calls.record(callId, talked);
      if (talked) {
        setState("done");
        setTimeout(() => navigate("/"), 1200);
      } else {
        setState("missed");
      }
    } catch (e) {
      setError(String(e));
      setState("ask");
    }
  }

  return (
    <section style={{ padding: 16, maxWidth: 480 }}>
      <h2>Did you two talk?</h2>
      {error && <p style={{ color: "crimson" }}>{error}</p>}

      {state === "ask" && (
        <div style={{ display: "flex", gap: 8 }}>
          <button type="button" onClick={() => answer(true)}>
            Yes
          </button>
          <button type="button" onClick={() => answer(false)}>
            No
          </button>
        </div>
      )}
      {state === "saving" && <p>Saving…</p>}
      {state === "done" && <p>Saved. Anything to remember?</p>}
      {state === "missed" && (
        <p>
          Noted. We'll draft a "I'm free till 9, call me" message in the chat.
        </p>
      )}
    </section>
  );
}
