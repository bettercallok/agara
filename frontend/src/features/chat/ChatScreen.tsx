import { useEffect, useRef, useState, type ReactNode } from "react";
import "../../voice/voice.css";
import "../thoughts/thoughts.css";
import "./chat.css";
import { Player } from "../../voice/Player";
import { useWords } from "../../voice/words";
import { AgentCard } from "./AgentCard";
import { getMessage, type Message } from "./api";
import { Composer } from "./Composer";
import { useChat } from "./useChat";

/** The chat with your agent. The home screen can show it in the middle, with cards around it. */
export function ChatScreen({ title, corner }: { title?: string; corner?: ReactNode }) {
  const allWords = useWords();
  const words = allWords.chat;
  const chat = useChat();
  const [line, setLine] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const count = chat.messages?.length;

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [count, chat.sending]);

  return (
    <main className="screen chat">
      <header className="chat__head">
        <h1 className="title">{title ?? words.title}</h1>
        {corner}
      </header>
      {chat.hasFailed && (
        <div className="stack" role="alert">
          <p className="note note--problem">{words.offline}</p>
          <button type="button" className="button button--quiet" onClick={() => void chat.reload()}>
            {allWords.guest.tryAgain}
          </button>
        </div>
      )}
      {count === 0 && !chat.sending && <Hello onExample={setLine} />}

      <ol className="chat__list" role="log">
        {chat.messages?.map((message, place, all) => (
          <li key={message.id} className={`chat__message chat__message--${message.author}`}>
            {message.author === "me" ? (
              <Mine message={message} />
            ) : (
              <AgentCard
                message={message}
                isSettledLater={isSettledLater(message, all.slice(place + 1))}
                onChanged={chat.reload}
              />
            )}
          </li>
        ))}
        {chat.sending && (
          <li className="chat__message chat__message--me">
            <p className="bubble">{chat.sending}</p>
          </li>
        )}
      </ol>
      {chat.sending && (
        <p className="note" role="status">
          {words.thinking}
        </p>
      )}
      {chat.isKept && !chat.sending && (
        <p className="note" role="status">
          {words.kept}
        </p>
      )}
      <div ref={end} className="chat__end" />
      <Composer line={line} onLine={setLine} isBusy={chat.sending !== null} onSay={chat.say} />
      <p className="note chat__privacy">{words.privacy}</p>
    </main>
  );
}

function Hello({ onExample }: { onExample: (line: string) => void }) {
  const words = useWords().chat;
  return (
    <section className="stack">
      <p className="title">{words.hello}</p>
      <p className="note">{words.helloBody}</p>
      {words.examples.map((example) => (
        <button
          key={example}
          type="button"
          className="button button--quiet"
          onClick={() => onExample(example)}
        >
          {example}
        </button>
      ))}
    </section>
  );
}

function Mine({ message }: { message: Message }) {
  const words = useWords().chat;
  // The chat reloads often, and a new link to the same note would cut off one that is playing.
  const [voice] = useState(message.voice_url);
  return (
    <div className="bubble">
      {voice && (
        <Player
          src={voice}
          label={words.yourNote}
          durationMs={message.duration_ms}
          look="quiet"
          renew={async () => (await getMessage(message.id)).voice_url}
        />
      )}
      {message.words && <p>{message.words}</p>}
    </div>
  );
}

/** The same request comes up again once it is settled, and then the first card can be short. */
function isSettledLater(message: Message, later: Message[]): boolean {
  const card = message.card;
  if (card?.kind !== "moment") return false;
  return later.some(
    (other) => other.card?.kind === "moment" && other.card.moment_id === card.moment_id,
  );
}
