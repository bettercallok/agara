import { useEffect, useMemo, useState } from "react";
import { HttpError } from "../../voice/http";
import { sendOrKeep } from "../../voice/outbox";
import { shrinkPhoto } from "../../voice/photo";
import { Recorder } from "../../voice/Recorder";
import { languageName } from "../../voice/ThoughtContent";
import type { Kind } from "../../voice/thought";
import { useWords } from "../../voice/words";
import { type Person, type Thought, THOUGHTS_PATH } from "./api";

const KINDS: Kind[] = ["voice", "photo", "text"];
const MAX_WORDS = 800;

export interface MissedCall {
  /** When the person who called stops being free, if we know. */
  freeUntil?: Date;
}

interface ComposeProps {
  person: Person;
  missedCall?: MissedCall;
  onKept: () => void;
  onReady: (thought: Thought) => void;
}

/** Record a voice note, choose a photo or write a line. */
export function Compose({ person, missedCall, onKept, onReady }: ComposeProps) {
  const words = useWords();
  const [kind, setKind] = useState<Kind>("voice");
  const [isSending, setIsSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function send(fields: Record<string, string>, file?: Blob) {
    setIsSending(true);
    setProblem(null);
    try {
      const answer = await sendOrKeep<Thought>({
        path: THOUGHTS_PATH,
        fields: { person_id: person.id, kind, ...fields },
        file,
      });
      if (answer === "kept") onKept();
      else onReady(answer);
    } catch (error) {
      setProblem((error instanceof HttpError && error.message) || words.compose.failed);
      setIsSending(false);
    }
  }

  const title = missedCall
    ? words.compose.missedTitle(person.nickname)
    : words.compose.title(person.nickname);
  const starter = missedCall && words.compose.missedLine(timeOf(missedCall.freeUntil, words.locale));
  const sendLabel = isSending ? words.compose.preparing : words.compose.prepare(person.nickname);
  return (
    <>
      <h1 className="title">{title}</h1>
      <fieldset className="kinds" disabled={isSending}>
        <legend className="sr-only">{title}</legend>
        {KINDS.map((choice) => (
          <label key={choice} className="kinds__choice">
            <input
              type="radio"
              name="kind"
              checked={kind === choice}
              onChange={() => setKind(choice)}
            />
            <span>{words.compose.kinds[choice]}</span>
          </label>
        ))}
      </fieldset>

      {kind === "voice" && (
        <>
          {starter && (
            <p className="note">
              {words.compose.couldSay} <q>{starter}</q>
            </p>
          )}
          <Recorder
            sendLabel={sendLabel}
            isSending={isSending}
            onSend={({ blob, durationMs }) => void send({ duration_ms: String(durationMs) }, blob)}
          />
        </>
      )}
      {kind === "photo" && (
        <PhotoForm
          sendLabel={sendLabel}
          isSending={isSending}
          onSend={async (photo, caption) => send({ words: caption }, await shrinkPhoto(photo))}
        />
      )}
      {kind === "text" && (
        <LineForm
          label={words.compose.line(person.nickname)}
          starter={starter}
          sendLabel={sendLabel}
          isSending={isSending}
          onSend={(line) => void send({ words: line })}
        />
      )}

      {problem && (
        <p className="note note--problem" role="alert">
          {problem}
        </p>
      )}
      <p className="note">
        {words.compose.privacy(languageName(words.languageNames, person.language))}
      </p>
    </>
  );
}

function timeOf(date: Date | undefined, locale: string): string | undefined {
  if (!date) return undefined;
  const minute = date.getMinutes() ? "2-digit" : undefined;
  return new Intl.DateTimeFormat(locale, { hour: "numeric", minute }).format(date);
}

interface LineFormProps {
  label: string;
  starter?: string;
  sendLabel: string;
  isSending: boolean;
  onSend: (line: string) => void;
}

function LineForm({ label, starter = "", sendLabel, isSending, onSend }: LineFormProps) {
  const [line, setLine] = useState(starter);
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault();
        onSend(line);
      }}
    >
      <label className="stack">
        <span>{label}</span>
        <textarea
          className="writing"
          value={line}
          maxLength={MAX_WORDS}
          onChange={(event) => setLine(event.target.value)}
        />
      </label>
      <button className="button button--main" disabled={isSending || !line.trim()}>
        {sendLabel}
      </button>
    </form>
  );
}

interface PhotoFormProps {
  sendLabel: string;
  isSending: boolean;
  onSend: (photo: File, caption: string) => void;
}

function PhotoForm({ sendLabel, isSending, onSend }: PhotoFormProps) {
  const words = useWords().compose;
  const [photo, setPhoto] = useState<File | null>(null);
  const [caption, setCaption] = useState("");
  const url = useMemo(() => (photo ? URL.createObjectURL(photo) : null), [photo]);
  useEffect(
    () => () => {
      if (url) URL.revokeObjectURL(url);
    },
    [url],
  );

  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault();
        if (photo) onSend(photo, caption);
      }}
    >
      {url && <img className="chosen-photo" src={url} alt={words.chosenPhoto} />}
      <label className="button button--quiet file-button">
        {photo ? words.changePhoto : words.choosePhoto}
        <input
          type="file"
          accept="image/*"
          className="sr-only"
          onChange={(event) => setPhoto(event.target.files?.[0] ?? photo)}
        />
      </label>
      {photo && (
        <>
          <label className="stack">
            <span>{words.caption}</span>
            <textarea
              className="writing"
              value={caption}
              maxLength={MAX_WORDS}
              onChange={(event) => setCaption(event.target.value)}
            />
          </label>
          <button className="button button--main" disabled={isSending}>
            {sendLabel}
          </button>
        </>
      )}
    </form>
  );
}
