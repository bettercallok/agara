import { useCallback, useEffect, useState } from "react";
import { Letter } from "../../voice/Letter";
import { ThoughtContent } from "../../voice/ThoughtContent";
import { useLiveThought } from "../../voice/thought";
import { useWords } from "../../voice/words";
import {
  correctWords,
  getThought,
  type Person,
  type Share,
  shareThought,
  stopSharing,
  type Thought,
  tryWordsAgain,
} from "./api";

interface SentThoughtProps {
  initial: Thought;
  person: Person;
  myName: string;
  onAnother: () => void;
}

/** The link to send, and exactly what the other person will see. */
export function SentThought({ initial, person, myName, onAnother }: SentThoughtProps) {
  const words = useWords();
  const load = useCallback(() => getThought(initial.id), [initial.id]);
  const { thought, setThought, renew } = useLiveThought(initial, load);
  const isUnfinished = thought.words_state === "failed" || thought.words_state === "partial";

  return (
    <>
      <ShareLink thoughtId={thought.id} name={person.nickname} />

      <section className="stack">
        <h2 className="title">{words.sent.preview(person.nickname)}</h2>
        <Letter from={myName} to={person.nickname} date={new Date(thought.created_at)}>
          <ThoughtContent thought={thought} from={myName} renew={renew} />
        </Letter>
        {isUnfinished && (
          <>
            <p className="note" role="status">
              {words.sent.noWords(person.nickname)}
            </p>
            <button
              type="button"
              className="button button--quiet"
              onClick={() => void tryWordsAgain(thought.id).then(setThought, () => undefined)}
            >
              {words.sent.tryAgain}
            </button>
          </>
        )}
        {thought.words && thought.words_state !== "pending" && (
          <FixWords
            key={thought.words}
            words={thought.words}
            onSave={async (fixed) => setThought(await correctWords(thought.id, fixed))}
          />
        )}
      </section>

      <button type="button" className="button button--quiet" onClick={onAnother}>
        {words.sent.another}
      </button>
    </>
  );
}

function ShareLink({ thoughtId, name }: { thoughtId: string; name: string }) {
  const words = useWords();
  const [share, setShare] = useState<Share | null>(null);
  const [state, setState] = useState<"making" | "ready" | "copied" | "cancelled" | "failed">(
    "making",
  );

  const make = useCallback(async () => {
    setState("making");
    try {
      setShare(await shareThought(thoughtId));
      setState("ready");
    } catch {
      setState("failed");
    }
  }, [thoughtId]);

  useEffect(() => {
    void make();
  }, [make]);

  if (state === "cancelled") {
    return (
      <p className="title" role="status">
        {words.sent.cancelled}
      </p>
    );
  }
  if (state === "failed") {
    return (
      <div className="stack" role="alert">
        <p className="note note--problem">{words.compose.failed}</p>
        <button type="button" className="button button--main" onClick={() => void make()}>
          {words.guest.tryAgain}
        </button>
      </div>
    );
  }
  if (!share) {
    return (
      <p className="title" role="status">
        {words.compose.preparing}
      </p>
    );
  }
  return (
    <section className="stack">
      <h1 className="title">{words.sent.title(name)}</h1>
      <p className="note">{words.sent.body(name)}</p>
      {/* A plain link, because phones block windows that a script opens. */}
      <a className="button button--main" href={share.whatsapp_url} target="_blank" rel="noreferrer">
        {words.sent.whatsapp}
      </a>
      <button
        type="button"
        className="button button--quiet"
        onClick={() =>
          void navigator.clipboard.writeText(share.url).then(
            () => setState("copied"),
            () => setState("failed"),
          )
        }
      >
        {state === "copied" ? words.sent.copied : words.sent.copy}
      </button>
      <button
        type="button"
        className="button button--plain"
        onClick={() =>
          void stopSharing(thoughtId).then(
            () => setState("cancelled"),
            () => setState("failed"),
          )
        }
      >
        {words.sent.cancelLink}
      </button>
    </section>
  );
}

function FixWords({ words: heard, onSave }: { words: string; onSave: (w: string) => Promise<void> }) {
  const words = useWords();
  const [draft, setDraft] = useState<string | null>(null);
  const [hasFailed, setHasFailed] = useState(false);

  if (draft === null) {
    return (
      <button type="button" className="button button--plain" onClick={() => setDraft(heard)}>
        {words.sent.fix}
      </button>
    );
  }
  return (
    <form
      className="stack"
      onSubmit={(event) => {
        event.preventDefault();
        setHasFailed(false);
        onSave(draft).then(
          () => setDraft(null),
          () => setHasFailed(true),
        );
      }}
    >
      <label className="stack">
        <span>{words.sent.fixLabel}</span>
        <textarea
          className="writing"
          value={draft}
          maxLength={800}
          onChange={(event) => setDraft(event.target.value)}
        />
      </label>
      {hasFailed && (
        <p className="note note--problem" role="alert">
          {words.compose.failed}
        </p>
      )}
      <button className="button button--main" disabled={!draft.trim()}>
        {words.sent.save}
      </button>
    </form>
  );
}
