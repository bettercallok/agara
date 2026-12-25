import { useState } from "react";
import { Player } from "../../voice/Player";
import { whenOf } from "../../voice/when";
import { useWords } from "../../voice/words";
import type { Run } from "./AgentCard";
import { getMessage, type PlanCard, sayYes } from "./api";

interface PlanViewProps {
  messageId: string;
  card: PlanCard;
  isBusy: boolean;
  run: Run;
}

/** What will be sent, to whom, and the one tap that sends it. */
export function PlanView({ messageId, card, isBusy, run }: PlanViewProps) {
  const words = useWords();
  const { nickname, minutes, options } = card;
  const [voice] = useState(card.voice_url);
  const [isLine, setIsLine] = useState(!voice);
  const [line, setLine] = useState(card.words_to_send ?? (minutes ? words.chat.line : ""));
  const yes = card.has_app
    ? minutes
      ? words.chat.yesAsk(nickname)
      : words.chat.yesSend(nickname)
    : words.chat.yesLink(nickname);

  return (
    <>
      <h2 className="card__title">
        {minutes ? words.chat.askTitle(nickname, minutes) : words.chat.sendTitle(nickname)}
      </h2>
      {options.length > 0 && (
        <div>
          <p>{words.chat.choices(nickname)}</p>
          <ul className="card__times">
            {options.map((start) => (
              <li key={start}>{whenOf(start, words.locale)}</li>
            ))}
          </ul>
        </div>
      )}
      {voice && !isLine ? (
        <div className="stack">
          <p>{words.chat.withNote(nickname)}</p>
          <Player
            src={voice}
            label={words.chat.yourNote}
            durationMs={card.voice_ms}
            look="quiet"
            renew={async () => {
              const fresh = (await getMessage(messageId)).card;
              return fresh?.kind === "plan" ? fresh.voice_url : null;
            }}
          />
          {card.voice_words && <q className="note">{card.voice_words}</q>}
        </div>
      ) : (
        <label className="stack">
          <span>{words.chat.withLine(nickname)}</span>
          <textarea
            className="writing card__line"
            value={line}
            maxLength={800}
            onChange={(event) => setLine(event.target.value)}
          />
        </label>
      )}
      <button
        type="button"
        className="button button--main"
        disabled={isBusy || (isLine && !line.trim())}
        onClick={() => run(() => sayYes(messageId, isLine ? line : null))}
      >
        {yes}
      </button>
      {voice && (
        <button
          type="button"
          className="button button--plain"
          disabled={isBusy}
          onClick={() => setIsLine(!isLine)}
        >
          {isLine ? words.chat.useNote : words.chat.useLine}
        </button>
      )}
      <p className="note">{words.chat.change}</p>
    </>
  );
}
