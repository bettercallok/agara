import { clockOf, dayOf } from "../../voice/when";
import { useWords } from "../../voice/words";
import type { CalendarCard } from "./api";

/** What is in your own calendar, day by day. */
export function CalendarView({ card }: { card: CalendarCard }) {
  const { chat: words, locale } = useWords();
  if (card.state === "not_connected") {
    return (
      <>
        <p>{words.calendarOff}</p>
        <a className="button button--main" href="/settings">
          {words.connectCalendar}
        </a>
      </>
    );
  }
  if (card.state === "unavailable") return <p>{words.calendarDown}</p>;

  // The end is midnight after the last day, so it is one moment too late.
  const first = dayOf(card.start, locale);
  const last = dayOf(new Date(Date.parse(card.end) - 1).toISOString(), locale);
  const span = first === last ? first : `${first} – ${last}`;
  if (card.events.length === 0) return <p>{words.nothingPlanned(span)}</p>;
  return (
    <>
      <h2 className="card__title">{span}</h2>
      <ul className="lines">
        {card.events.map((event, place) => (
          <li key={place} className="lines__one">
            <span>
              {event.title || words.busy}
              <span className="note lines__when">
                {first !== last && `${dayOf(event.start, locale)}, `}
                {event.all_day
                  ? words.allDay
                  : `${clockOf(event.start, locale)} – ${clockOf(event.end, locale)}`}
              </span>
            </span>
          </li>
        ))}
      </ul>
    </>
  );
}
