import { useCallback, useState } from "react";
import { Letter } from "../../voice/Letter";
import { ThoughtContent } from "../../voice/ThoughtContent";
import { useLiveThought } from "../../voice/thought";
import { useWords } from "../../voice/words";
import { correctWords, getThought, type Person, type Thought } from "./api";
import { RetryWords } from "./RetryWords";
import { ShareLink } from "./ShareLink";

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

  return (
    <>
      <ShareLink thoughtId={thought.id} name={person.nickname} />

      <section className="stack">
        <h2 className="title">{words.sent.preview(person.nickname)}</h2>
        <Letter from={myName} to={person.nickname} date={new Date(thought.created_at)}>
          <ThoughtContent thought={thought} from={myName} renew={renew} />
        </Letter>
        <RetryWords
          thought={thought}
          note={words.sent.noWords(person.nickname)}
          onRetried={setThought}
        />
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
