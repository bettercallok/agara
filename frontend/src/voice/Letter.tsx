import type { ReactNode } from "react";
import { useWords } from "./words";

interface LetterProps {
  from: string;
  fromPhotoUrl?: string | null;
  to: string;
  date: Date;
  children: ReactNode;
}

/** An inland letter: the sender's face is the stamp, and the day it was sent is the postmark. */
export function Letter({ from, fromPhotoUrl, to, date, children }: LetterProps) {
  const words = useWords();
  const day = date.toLocaleDateString(words.locale, { day: "numeric", month: "short" });
  return (
    <article className="letter">
      <header className="letter__head">
        <dl className="letter__names">
          <div>
            <dt>{words.letter.to}</dt>
            <dd className="letter__to">{to}</dd>
          </div>
          <div>
            <dt>{words.letter.from}</dt>
            <dd>{from}</dd>
          </div>
        </dl>
        <div className="stamp">
          {fromPhotoUrl ? (
            <img className="stamp__face" src={fromPhotoUrl} alt="" />
          ) : (
            <span className="stamp__face stamp__face--letter" aria-hidden="true">
              {[...from][0]}
            </span>
          )}
          <time className="postmark" dateTime={date.toISOString()}>
            {day}
          </time>
        </div>
      </header>
      <div className="letter__body">{children}</div>
    </article>
  );
}
