import { useState } from "react";
import { HttpError } from "../../voice/http";
import { TimeButtons } from "../../voice/TimeButtons";
import { whenOf } from "../../voice/when";
import { useWords } from "../../voice/words";
import { answerTime, type GuestMoment } from "./api";

interface PickTimeProps {
  token: string;
  from: string;
  initial: GuestMoment;
}

/** "When can we talk?", answered with one tap. */
export function PickTime({ token, from, initial }: PickTimeProps) {
  const words = useWords();
  const [moment, setMoment] = useState(initial);
  const [isBusy, setIsBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function answer(start: string | null) {
    setIsBusy(true);
    setProblem(null);
    try {
      setMoment(await answerTime(token, start));
    } catch (error) {
      // The backend's sentences are in English, so they are only for those who read it.
      const isShown = error instanceof HttpError && words.locale === "en-IN";
      setProblem((isShown && error.message) || words.guest.failed);
    } finally {
      setIsBusy(false);
    }
  }

  if (moment.chosen_start) {
    return (
      <section className="stack agreed" role="status">
        <h2 className="title">{words.times.agreed(from)}</h2>
        <p className="agreed__time">{whenOf(moment.chosen_start, words.locale)}</p>
        {moment.join_url ? (
          <a className="button button--main" href={moment.join_url}>
            {words.times.join}
          </a>
        ) : (
          <p className="note">{words.times.keepPhoneNear}</p>
        )}
      </section>
    );
  }
  if (moment.options.length === 0) {
    return (
      <section className="stack" role="status">
        <h2 className="title">{moment.none_suited ? words.times.noneTitle : words.times.over}</h2>
        <p className="note">{words.times.sayWhen(from)}</p>
      </section>
    );
  }
  return (
    <section className="stack">
      <h2 className="title">{words.times.question(from, moment.minutes)}</h2>
      <TimeButtons options={moment.options} isBusy={isBusy} onAnswer={(start) => void answer(start)} />
      {problem && (
        <p className="note note--problem" role="alert">
          {problem}
        </p>
      )}
    </section>
  );
}
