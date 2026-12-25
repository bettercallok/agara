import { useCallback, useEffect, useState } from "react";
import { Letter } from "../../voice/Letter";
import { ThoughtContent } from "../../voice/ThoughtContent";
import { useLiveThought } from "../../voice/thought";
import { useWords } from "../../voice/words";
import { getThought, listThoughts, markOpened, type Person, type Thought } from "./api";
import { RetryWords } from "./RetryWords";

const CHECK_EVERY_MS = 10_000;

interface RepliesProps {
  person: Person;
  myName: string;
}

/** What this person has sent back, newest first. Also made for the person screen. */
export function Replies({ person, myName }: RepliesProps) {
  const words = useWords();
  const [replies, setReplies] = useState<Thought[]>([]);

  useEffect(() => {
    let isCurrent = true;
    async function check() {
      if (document.hidden) return;
      const all = await listThoughts(person.id).catch(() => null);
      if (isCurrent && all) setReplies(all.filter((thought) => thought.from_side === "them"));
    }
    void check();
    const timer = window.setInterval(check, CHECK_EVERY_MS);
    document.addEventListener("visibilitychange", check);
    return () => {
      isCurrent = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [person.id]);

  if (replies.length === 0) return null;
  return (
    <section className="stack">
      <h2 className="title">{words.sent.replies(person.nickname)}</h2>
      {replies.map((reply) => (
        <Reply key={reply.id} initial={reply} person={person} myName={myName} />
      ))}
    </section>
  );
}

function Reply({ initial, person, myName }: RepliesProps & { initial: Thought }) {
  const words = useWords();
  const load = useCallback(() => getThought(initial.id), [initial.id]);
  const { thought, setThought, renew } = useLiveThought(initial, load);

  useEffect(() => {
    if (!initial.opened_at) void markOpened(initial.id).catch(() => undefined);
  }, [initial.id, initial.opened_at]);

  return (
    <div className="stack">
      <Letter from={person.nickname} to={myName} date={new Date(thought.created_at)}>
        <ThoughtContent thought={thought} from={person.nickname} renew={renew} />
      </Letter>
      <RetryWords
        thought={thought}
        note={words.sent.noReplyWords(person.nickname)}
        onRetried={setThought}
      />
    </div>
  );
}
