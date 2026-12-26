import { useCallback, useState } from "react";
import { TimeButtons } from "../../voice/TimeButtons";
import { whenOf } from "../../voice/when";
import { useWords } from "../../voice/words";
import { Received, type Run, WhatsAppLink } from "./AgentCard";
import {
  addMeetLink,
  answerMoment,
  declineMoment,
  getMessage,
  letAgentAgree,
  lookLater,
  type MomentCard,
} from "./api";

interface MomentViewProps {
  messageId: string;
  card: MomentCard;
  isBusy: boolean;
  run: Run;
}

/** A request to talk, from the first question to the link both people join with. */
export function MomentView({ messageId, card, isBusy, run }: MomentViewProps) {
  const { chat: words, locale } = useWords();
  const { nickname } = card;
  const isOff = card.moved_from && <p>{words.isOff(whenOf(card.moved_from, locale))}</p>;
  if (card.state === "cancelled") {
    return (
      <>
        <h2 className="card__title">
          {card.moved_from ? words.cancelled(nickname) : words.stopped(nickname)}
        </h2>
        {isOff}
      </>
    );
  }
  if (card.state === "agreed") return <Agreed card={card} isBusy={isBusy} run={run} />;
  if (card.state === "over") return <h2 className="card__title">{words.over}</h2>;
  if (card.state === "none_suited") {
    return card.is_mine ? (
      <>
        <h2 className="card__title">
          {card.has_app ? words.notThisTime(nickname) : words.noneSuited(nickname)}
        </h2>
        <p>{words.tryAnother}</p>
      </>
    ) : (
      <h2 className="card__title">{words.youDeclined(nickname)}</h2>
    );
  }
  if (card.state === "out_of_times") {
    return <OutOfTimes card={card} isBusy={isBusy} run={run} />;
  }
  if (!card.is_mine) {
    return <Question messageId={messageId} card={card} isBusy={isBusy} run={run} />;
  }
  return (
    <>
      <h2 className="card__title">
        {!card.has_app
          ? words.askedLink(nickname)
          : card.is_again
            ? words.askedAgain(nickname)
            : words.asked(nickname)}
      </h2>
      {isOff}
      {card.is_again && <Times options={card.options} />}
      <p>{words.askedBody}</p>
      {!card.has_app && card.thought_id && (
        <WhatsAppLink thoughtId={card.thought_id} name={nickname} />
      )}
    </>
  );
}

export function Times({ options }: { options: string[] }) {
  const { locale } = useWords();
  return (
    <ul className="card__times">
      {options.map((start) => (
        <li key={start}>{whenOf(start, locale)}</li>
      ))}
    </ul>
  );
}

/** Nothing is left that suits both. Only the asker can say where else to look. */
function OutOfTimes({ card, isBusy, run }: Omit<MomentViewProps, "messageId">) {
  const { chat: words, locale } = useWords();
  return (
    <>
      <h2 className="card__title">{words.outOfTimes(card.nickname)}</h2>
      {card.moved_from && <p>{words.isOff(whenOf(card.moved_from, locale))}</p>}
      <p>{card.is_mine ? words.outOfTimesBody : words.waitForLater(card.nickname)}</p>
      {card.is_mine && (
        <button
          type="button"
          className="button button--main"
          disabled={isBusy}
          onClick={() => run(() => lookLater(card.moment_id))}
        >
          {words.lookLater}
        </button>
      )}
    </>
  );
}

function Question({ messageId, card, isBusy, run }: MomentViewProps) {
  const { chat: words, locale } = useWords();
  const { thought } = card;
  const load = useCallback(async () => {
    const fresh = (await getMessage(messageId)).card;
    if (fresh?.kind !== "moment" || !fresh.thought) throw new Error("no longer there");
    return fresh.thought;
  }, [messageId]);
  return (
    <>
      <h2 className="card__title">
        {card.is_again
          ? words.otherTimes(card.nickname, card.minutes)
          : words.wantsToTalk(card.nickname, card.minutes)}
      </h2>
      {card.moved_from && <p>{words.isOff(whenOf(card.moved_from, locale))}</p>}
      {thought && !card.is_again && <Received initial={thought} from={card.nickname} load={load} />}
      <TimeButtons
        options={card.options}
        isBusy={isBusy}
        noneLabel={words.findOthers}
        onAnswer={(start) => run(() => answerMoment(card.moment_id, start, card.round))}
      />
      <button
        type="button"
        className="button button--plain"
        disabled={isBusy}
        onClick={() => run(() => declineMoment(card.moment_id))}
      >
        {words.notNow}
      </button>
      <div className="card__more stack">
        <p className="note">{words.letAgentBody(card.nickname)}</p>
        <button
          type="button"
          className="button button--quiet"
          disabled={isBusy}
          onClick={() => run(() => letAgentAgree(card.moment_id, true))}
        >
          {words.letAgent}
        </button>
      </div>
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
      {card.agent_may_agree && (
        <div className="card__more stack">
          <p className="note">{words.chat.agentMayAgree(card.nickname)}</p>
          <button
            type="button"
            className="button button--plain"
            disabled={isBusy}
            onClick={() => run(() => letAgentAgree(card.moment_id, false))}
          >
            {words.chat.askMeFirst}
          </button>
        </div>
      )}
    </>
  );
}
