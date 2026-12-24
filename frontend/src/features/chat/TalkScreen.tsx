import { useState } from "react";
import { api, type ChatResponse } from "../../api/client";
import { ConfirmCard } from "../../components/ConfirmCard";

/**
 * Talk screen — text in, assistant reply + optional confirm card out.
 * Voice (Saaras) is Om's turf; this screen stays text-first for Day 1.
 */
export function TalkScreen() {
  const [text, setText] = useState("");
  const [reply, setReply] = useState<ChatResponse | null>(null);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send() {
    if (!text.trim()) return;
    setSending(true);
    setError(null);
    try {
      const r = await api.agent.chat(text);
      setReply(r);
    } catch (e) {
      setError(String(e));
    } finally {
      setSending(false);
    }
  }

  return (
    <section style={{ padding: 16, maxWidth: 480 }}>
      <h2>Talk</h2>
      <p style={{ color: "#555" }}>
        Try: <em>remind me to call Dadi when I'm free</em>.
      </p>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="type a request…"
          style={{ width: "100%", padding: 10, fontSize: 16 }}
          aria-label="chat input"
        />
        <button type="submit" disabled={sending} style={{ marginTop: 8 }}>
          {sending ? "Sending…" : "Send"}
        </button>
      </form>

      {error && <p style={{ color: "crimson" }}>{error}</p>}

      {reply && (
        <div style={{ marginTop: 16 }}>
          <p>{reply.reply}</p>
          {reply.card && (
            <ConfirmCard
              actionId={reply.card.action_id}
              text={reply.card.confirm_text}
              onConfirmed={() => setReply({ reply: "Saved.", card: null })}
              onRejected={() => setReply({ reply: "No worries.", card: null })}
            />
          )}
        </div>
      )}
    </section>
  );
}
