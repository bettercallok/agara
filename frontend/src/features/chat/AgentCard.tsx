import { type ReactNode, useCallback, useState } from "react";
import { HttpError } from "../../voice/http";
import { ThoughtContent } from "../../voice/ThoughtContent";
import { type ThoughtView, useLiveThought } from "../../voice/thought";
import { whenOf } from "../../voice/when";
import { useWords } from "../../voice/words";
import { ShareLink } from "../thoughts/ShareLink";
import {
  type CallCard,
  choosePerson,
  getMessage,
  type Message,
  type ThoughtCard,
  type WhoCard,
} from "./api";
import { CalendarView } from "./CalendarView";
import { CancelView, MoveView } from "./ChangeViews";
import { MomentView } from "./MomentView";
import { PlanView } from "./PlanView";
import { ReminderList, ReminderView } from "./ReminderViews";

interface AgentCardProps {
  message: Message;
  /** A later card shows how this request ended, so this one is kept short. */
  isSettledLater: boolean;
  onChanged: () => Promise<void>;
}

/** What the agent answers with. Every kind of card has its own buttons, and no typing is needed. */
export function AgentCard({ message, isSettledLater, onChanged }: AgentCardProps) {
  const words = useWords().chat;
  const { run, isBusy, problem } = useAction(onChanged);
  const { card } = message;
  if (!card) return null;

  function content(shown: NonNullable<Message["card"]>): ReactNode {
    switch (shown.kind) {
      case "who":
        return (
          <WhoView
            card={shown}
            isBusy={isBusy}
            onChoose={(personId) => run(() => choosePerson(message.id, personId))}
          />
        );
      case "plan":
        return <PlanView messageId={message.id} card={shown} isBusy={isBusy} run={run} />;
      case "moment":
        return isSettledLater ? (
          <p>{words.earlier(shown.nickname)}</p>
        ) : (
          <MomentView messageId={message.id} card={shown} isBusy={isBusy} run={run} />
        );
      case "move":
        return <MoveView messageId={message.id} card={shown} isBusy={isBusy} run={run} />;
      case "cancel":
        return <CancelView messageId={message.id} card={shown} isBusy={isBusy} run={run} />;
      case "thought":
        return <ThoughtCardView messageId={message.id} card={shown} />;
      case "call":
        return <CallView card={shown} />;
      case "no_times":
        return <p>{words.noTimes(shown.nickname)}</p>;
      case "help":
        return <p>{words.helpFor[shown.why]}</p>;
      case "reminder":
        return <ReminderView card={shown} isBusy={isBusy} run={run} />;
      case "reminders":
        return <ReminderList list={shown.reminders} isBusy={isBusy} run={run} />;
      case "calendar":
        return <CalendarView card={shown} />;
    }
  }

  return (
    <div className="card stack">
      {content(card)}
      {problem && (
        <p className="note note--problem" role="alert">
          {problem}
        </p>
      )}
    </div>
  );
}

export type Run = (action: () => Promise<unknown>) => void;

/** Does one thing at a time, then shows how the chat stands now. */
function useAction(onChanged: () => Promise<void>): {
  run: Run;
  isBusy: boolean;
  problem: string | null;
} {
  const words = useWords().chat;
  const [isBusy, setIsBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function act(action: () => Promise<unknown>) {
    setIsBusy(true);
    setProblem(null);
    try {
      await action();
      await onChanged();
    } catch (error) {
      setProblem((error instanceof HttpError && error.message) || words.failed);
    } finally {
      setIsBusy(false);
    }
  }
  return { run: (action) => void act(action), isBusy, problem };
}

interface WhoViewProps {
  card: WhoCard;
  isBusy: boolean;
  onChoose: (personId: string) => void;
}

function WhoView({ card, isBusy, onChoose }: WhoViewProps) {
  const words = useWords().chat.who;
  const question =
    card.why === "not_in_circle" && card.name_said
      ? words.not_in_circle(card.name_said)
      : words[card.why === "not_in_circle" ? "nobody_named" : card.why];
  return (
    <>
      <h2 className="card__title">{question}</h2>
      <div className="people">
        {card.people.map((person) => (
          <button
            key={person.person_id}
            type="button"
            className="button button--quiet"
            disabled={isBusy}
            onClick={() => onChoose(person.person_id)}
          >
            {person.nickname}
          </button>
        ))}
      </div>
    </>
  );
}

function CallView({ card }: { card: CallCard }) {
  const words = useWords();
  return (
    <>
      <h2 className="card__title">
        {card.best_time ? words.chat.callAt(card.nickname) : words.chat.callNow(card.nickname)}
      </h2>
      {card.best_time && (
        <p className="agreed__time">{whenOf(card.best_time, words.locale)}</p>
      )}
      {card.phone ? (
        <a className="button button--main" href={`tel:${card.phone}`}>
          {words.chat.call(card.nickname)}
        </a>
      ) : (
        <p className="note">{words.chat.noNumber(card.nickname)}</p>
      )}
    </>
  );
}

function ThoughtCardView({ messageId, card }: { messageId: string; card: ThoughtCard }) {
  const words = useWords().chat;
  const load = useCallback(async () => {
    const fresh = await getMessage(messageId);
    return fresh.card?.kind === "thought" ? fresh.card.thought : card.thought;
  }, [messageId, card.thought]);
  if (!card.is_mine) {
    return (
      <>
        <h2 className="card__title">{words.from(card.nickname)}</h2>
        <Received initial={card.thought} from={card.nickname} load={load} />
      </>
    );
  }
  if (card.has_app) return <h2 className="card__title">{words.sent(card.nickname)}</h2>;
  return (
    <>
      <h2 className="card__title">{words.ready(card.nickname)}</h2>
      {card.thought_id && <WhatsAppLink thoughtId={card.thought_id} name={card.nickname} />}
    </>
  );
}

interface ReceivedProps {
  initial: ThoughtView;
  from: string;
  /** Must keep its identity between renders. */
  load: () => Promise<ThoughtView>;
}

/** Their real voice, then their words in your language. */
export function Received({ initial, from, load }: ReceivedProps) {
  const { thought, renew } = useLiveThought(initial, load);
  return <ThoughtContent thought={thought} from={from} renew={renew} />;
}

/** Each link is a new key, so one is only made when it is asked for. */
export function WhatsAppLink({ thoughtId, name }: { thoughtId: string; name: string }) {
  const words = useWords().chat;
  const [isWanted, setIsWanted] = useState(false);
  if (isWanted) return <ShareLink thoughtId={thoughtId} name={name} />;
  return (
    <button type="button" className="button button--main" onClick={() => setIsWanted(true)}>
      {words.getLink}
    </button>
  );
}
