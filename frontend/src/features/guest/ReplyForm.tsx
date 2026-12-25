import { useState } from "react";
import { HttpError } from "../../voice/http";
import { sendOrKeep } from "../../voice/outbox";
import { Recorder } from "../../voice/Recorder";
import { useOutbox } from "../../voice/useOutbox";
import { useWords } from "../../voice/words";
import { replyPath } from "./api";

type Step = "choose" | "voice" | "text" | "sent" | "kept";

interface ReplyFormProps {
  token: string;
  to: string;
  hasReplied: boolean;
}

export function ReplyForm({ token, to, hasReplied }: ReplyFormProps) {
  const words = useWords().guest;
  const [step, setStep] = useState<Step>(hasReplied ? "sent" : "choose");
  const [isSending, setIsSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [line, setLine] = useState("");
  const path = replyPath(token);

  // An answer from an earlier visit, or from before the signal dropped, has now arrived.
  useOutbox(path, () => setStep((now) => (now === "voice" || now === "text" ? now : "sent")));

  async function send(fields: Record<string, string>, file?: Blob) {
    setIsSending(true);
    setProblem(null);
    try {
      const answer = await sendOrKeep({ path, fields, file });
      setLine("");
      setStep(answer === "kept" ? "kept" : "sent");
    } catch (error) {
      setProblem((error instanceof HttpError && error.message) || words.failed);
    } finally {
      setIsSending(false);
    }
  }

  function goTo(next: Step) {
    setProblem(null);
    setStep(next);
  }

  if (step === "sent" || step === "kept") {
    const isSent = step === "sent";
    return (
      <section className="stack">
        <div className="stack" role="status">
          <h2 className="title">{isSent ? words.sentTitle(to) : words.keptTitle}</h2>
          <p className="note">{isSent ? words.sentBody : words.keptBody}</p>
        </div>
        {isSent && (
          <button type="button" className="button button--quiet" onClick={() => goTo("choose")}>
            {words.replyAgain}
          </button>
        )}
      </section>
    );
  }

  return (
    <section className="stack">
      <h2 className="title">{words.replyTitle(to)}</h2>

      {step === "choose" && (
        <>
          <button type="button" className="button button--main" onClick={() => goTo("voice")}>
            {words.replyByVoice}
          </button>
          <button type="button" className="button button--quiet" onClick={() => goTo("text")}>
            {words.writeBack}
          </button>
        </>
      )}

      {step === "voice" && (
        <Recorder
          sendLabel={isSending ? words.sending : words.send}
          isSending={isSending}
          onSend={({ blob, durationMs }) =>
            void send({ kind: "voice", duration_ms: String(durationMs) }, blob)
          }
        />
      )}

      {step === "text" && (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            void send({ kind: "text", words: line });
          }}
        >
          <label className="stack">
            <span>{words.writeLabel}</span>
            <textarea
              className="writing"
              value={line}
              maxLength={800}
              autoFocus
              onChange={(event) => setLine(event.target.value)}
            />
          </label>
          <button className="button button--main" disabled={isSending || !line.trim()}>
            {isSending ? words.sending : words.send}
          </button>
        </form>
      )}

      {problem && (
        <p className="note note--problem" role="alert">
          {problem}
        </p>
      )}
      {step !== "choose" && (
        <button
          type="button"
          className="button button--plain"
          disabled={isSending}
          onClick={() => goTo("choose")}
        >
          {words.cancel}
        </button>
      )}
      <p className="note">{words.privacy(to)}</p>
    </section>
  );
}
