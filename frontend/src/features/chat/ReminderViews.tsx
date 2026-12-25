import { request } from "../../voice/http";
import { whenOf } from "../../voice/when";
import { useWords } from "../../voice/words";
import type { Run } from "./AgentCard";
import type { ReminderCard, ReminderLine } from "./api";

const finish = (id: string) => request<void>(`/v1/reminders/${id}/done`, { method: "POST" });
const remove = (id: string) => request<void>(`/v1/reminders/${id}`, { method: "DELETE" });

interface Doing {
  isBusy: boolean;
  run: Run;
}

/** One reminder: just kept, or due now. */
export function ReminderView({ card, isBusy, run }: Doing & { card: ReminderCard }) {
  const words = useWords();
  const { chat } = words;
  const isOver = card.state === "done" || card.state === "cancelled";
  return (
    <>
      <h2 className="card__title">
        {card.state === "done"
          ? chat.reminderDone
          : card.state === "cancelled"
            ? chat.reminderRemoved
            : card.is_due
              ? chat.reminderDue
              : chat.reminderKept}
      </h2>
      <p>{card.what}</p>
      {!isOver && !card.is_due && (
        <p className="note">{card.at ? whenOf(card.at, words.locale) : chat.reminderNoTime}</p>
      )}
      {!isOver && (
        <button
          type="button"
          className={`button ${card.is_due ? "button--main" : "button--quiet"}`}
          disabled={isBusy}
          onClick={() => run(() => (card.is_due ? finish : remove)(card.reminder_id))}
        >
          {card.is_due ? chat.markDone : chat.removeReminder}
        </button>
      )}
    </>
  );
}

/** Everything still open. */
export function ReminderList({ list, isBusy, run }: Doing & { list: ReminderLine[] }) {
  const words = useWords();
  if (list.length === 0) return <p>{words.chat.noReminders}</p>;
  return (
    <>
      <h2 className="card__title">{words.chat.yourReminders}</h2>
      <ul className="lines">
        {list.map((one) => (
          <li key={one.reminder_id} className="lines__one">
            <span>
              {one.what}
              {one.at && <span className="note lines__when">{whenOf(one.at, words.locale)}</span>}
            </span>
            <button
              type="button"
              className="button button--quiet"
              aria-label={words.chat.markDoneOf(one.what)}
              disabled={isBusy}
              onClick={() => run(() => finish(one.reminder_id))}
            >
              {words.chat.markDone}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}
