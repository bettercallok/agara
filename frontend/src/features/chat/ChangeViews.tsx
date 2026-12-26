import { whenOf } from "../../voice/when";
import { useWords } from "../../voice/words";
import type { Run } from "./AgentCard";
import { type CancelCard, type MoveCard, sayYes } from "./api";
import { Times } from "./MomentView";

interface ChangeProps<Card> {
  messageId: string;
  card: Card;
  isBusy: boolean;
  run: Run;
}

/** Other times for a call. Nothing changes for the other person before the yes. */
export function MoveView({ messageId, card, isBusy, run }: ChangeProps<MoveCard>) {
  const words = useWords();
  const { nickname, start, options } = card;
  if (options.length === 0) {
    return (
      <>
        <h2 className="card__title">{words.chat.noMove(nickname)}</h2>
        <p>{start ? words.chat.stillOn(whenOf(start, words.locale)) : words.chat.tryAnother}</p>
      </>
    );
  }
  return (
    <>
      <h2 className="card__title">
        {start ? words.chat.moveTitle(nickname) : words.chat.offerOthers(nickname)}
      </h2>
      {start && <p>{words.chat.agreedNow(whenOf(start, words.locale))}</p>}
      <div>
        <p>{words.chat.suitBoth}</p>
        <Times options={options} />
      </div>
      <button
        type="button"
        className="button button--main"
        disabled={isBusy}
        onClick={() => run(() => sayYes(messageId, null))}
      >
        {words.chat.yesMove}
      </button>
      <p className="note">{words.chat.nothingYet}</p>
    </>
  );
}

export function CancelView({ messageId, card, isBusy, run }: ChangeProps<CancelCard>) {
  const words = useWords();
  const { nickname, start } = card;
  return (
    <>
      <h2 className="card__title">
        {start ? words.chat.cancelTitle(nickname) : words.chat.stopTitle(nickname)}
      </h2>
      {start && <p className="agreed__time">{whenOf(start, words.locale)}</p>}
      {!card.has_app && <p>{words.chat.tellThem(nickname)}</p>}
      <button
        type="button"
        className="button button--main"
        disabled={isBusy}
        onClick={() => run(() => sayYes(messageId, null))}
      >
        {start ? words.chat.yesCancel : words.chat.yesStop}
      </button>
      <p className="note">{words.chat.nothingYet}</p>
    </>
  );
}
