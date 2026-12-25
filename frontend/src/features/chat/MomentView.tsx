import { useCallback, useState } from "react";
import { TimeButtons } from "../../voice/TimeButtons";
import { whenOf } from "../../voice/when";
import { useWords } from "../../voice/words";
import { Received, type Run, WhatsAppLink } from "./AgentCard";
import { addMeetLink, answerMoment, getMessage, type MomentCard } from "./api";

interface MomentViewProps {
  messageId: string;
  card: MomentCard;
  isBusy: boolean;
  run: Run;
}

/** A request to talk, from the first question to the link both people join with. */
export function MomentView({ messageId, card, isBusy, run }: MomentViewProps) {
  const words = useWords().chat;
  const { nickname } = card;
  if (card.state === "agreed") return <Agreed card={card} isBusy={isBusy} run={run} />;
  if (card.state === "over") return <h2 className="card__title">{words.over}</h2>;
  if (card.state === "none_suited") {
    return card.is_mine ? (
      <>
        <h2 className="card__title">{words.noneSuited(nickname)}</h2>
        <p>{words.tryAnother}</p>
      </>
    ) : (
      <h2 className="card__title">{words.youDeclined(nickname)}</h2>
    );
  }
  if (!card.is_mine) {
    return <Question messageId={messageId} card={card} isBusy={isBusy} run={run} />;
  }
  return (
    <>
      <h2 className="card__title">
        {card.has_app ? words.asked(nickname) : words.askedLink(nickname)}
      </h2>
      <p>{words.askedBody}</p>
      {!card.has_app && card.thought_id && (
        <WhatsAppLink thoughtId={card.thought_id} name={nickname} />
      )}
    </>
  );
}

function Question({ messageId, card, isBusy, run }: MomentViewProps) {
  const words = useWords().chat;
  const { thought } = card;
  const load = useCallback(async () => {
    const fresh = (await getMessage(messageId)).card;
    if (fresh?.kind !== "moment" || !fresh.thought) throw new Error("no longer there");
    return fresh.thought;
  }, [messageId]);
  return (
    <>
      <h2 className="card__title">{words.wantsToTalk(card.nickname, card.minutes)}</h2>
      {thought && <Received initial={thought} from={card.nickname} load={load} />}
      <TimeButtons
        options={card.options}
        isBusy={isBusy}
        onAnswer={(start) => run(() => answerMoment(card.moment_id, start))}
      />
    </>
  );
}

function Agreed({ card, isBusy, run }: Omit<MomentViewProps, "messageId">) {
  const words = useWords();
  const [url, setUrl] = useState("");
  return (
    <>
      <h2 className="card__title">{words.chat.agreed(card.nickname)}</h2>
      {card.chosen_start && (
        <p className="agreed__time">{whenOf(card.chosen_start, words.locale)}</p>
      )}
      {card.join_url && (
        <a className="button button--main" href={card.join_url} target="_blank" rel="noreferrer">
          {words.times.join}
        </a>
      )}
      {!card.join_url && card.way === "phone" && (
        <p>
          {card.is_mine
            ? words.chat.callThen(card.nickname)
            : words.chat.waitForCall(card.nickname)}
        </p>
      )}
      {!card.join_url && card.way === "meet" && (
        <form
          className="stack"
          onSubmit={(event) => {
            event.preventDefault();
            run(() => addMeetLink(card.moment_id, url));
          }}
        >
          <p>{words.chat.noLink}</p>
          <input
            className="composer__input"
            aria-label={words.chat.meetLink}
            placeholder="https://meet.google.com/"
            inputMode="url"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
          />
          <button className="button button--quiet" disabled={isBusy || !url.trim()}>
            {words.chat.addLink}
          </button>
        </form>
      )}
    </>
  );
}
