import { useState } from "react";
import { api } from "../api/client";

/**
 * Confirm card — the single UI for every proposed write (SRS §4, step 5).
 *
 * Shows the server-written confirm_text, Yes / No. "Yes" posts /actions/{id}/confirm
 * which runs the executor on the backend and marks the action confirmed.
 */
export interface ConfirmCardProps {
  actionId: string;
  text: string;
  onConfirmed?: (result: Record<string, unknown> | null) => void;
  onRejected?: () => void;
}

export function ConfirmCard({ actionId, text, onConfirmed, onRejected }: ConfirmCardProps) {
  const [state, setState] = useState<"idle" | "sending" | "done" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setState("sending");
    try {
      const r = await api.actions.confirm(actionId);
      setState("done");
      onConfirmed?.(r.result);
    } catch (e) {
      setError(String(e));
      setState("error");
    }
  }

  async function reject() {
    setState("sending");
    try {
      await api.actions.reject(actionId);
      setState("done");
      onRejected?.();
    } catch (e) {
      setError(String(e));
      setState("error");
    }
  }

  return (
    <div
      role="group"
      aria-label="Confirm action"
      style={{
        border: "1px solid #ddd",
        borderRadius: 12,
        padding: 16,
        maxWidth: 360,
      }}
    >
      <p style={{ margin: 0, fontSize: 16 }}>{text}</p>
      {state === "error" && (
        <p style={{ color: "crimson", marginTop: 8 }}>{error}</p>
      )}
      <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
        <button
          type="button"
          onClick={confirm}
          disabled={state === "sending" || state === "done"}
        >
          {state === "done" ? "Done" : "Yes"}
        </button>
        <button
          type="button"
          onClick={reject}
          disabled={state === "sending" || state === "done"}
        >
          No
        </button>
      </div>
    </div>
  );
}
