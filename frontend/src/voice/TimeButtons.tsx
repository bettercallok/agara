import { useWords } from "./words";
import { clockOf, dayOf } from "./when";

interface TimeButtonsProps {
  options: string[];
  isBusy: boolean;
  /** What the last button says, where it does more than say no. */
  noneLabel?: string;
  /** Called with null when none of the times suit. */
  onAnswer: (start: string | null) => void;
}

/** One large button for each time on offer. One tap is the whole answer. */
export function TimeButtons({ options, isBusy, noneLabel, onAnswer }: TimeButtonsProps) {
  const words = useWords();
  return (
    <div className="stack">
      {options.map((start) => (
        <button
          key={start}
          type="button"
          className="button button--quiet time-button"
          disabled={isBusy}
          onClick={() => onAnswer(start)}
        >
          <span>{dayOf(start, words.locale)}</span>
          <strong>{clockOf(start, words.locale)}</strong>
        </button>
      ))}
      <button
        type="button"
        className="button button--plain"
        disabled={isBusy}
        onClick={() => onAnswer(null)}
      >
        {noneLabel ?? words.times.none}
      </button>
    </div>
  );
}
