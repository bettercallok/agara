import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { type CalendarLink, disconnect, getCalendar, startConnecting } from "./api";
import { useCalendarWords } from "./words";

/** Connects your own Google Calendar. Shows nothing where the server can't offer it. */
export function CalendarSection() {
  const words = useCalendarWords();
  const [link, setLink] = useState<CalendarLink | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  // Google's page comes back here with how it went.
  const [query] = useSearchParams();
  const result = query.get("calendar");
  const [problem, setProblem] = useState<"failed" | "incomplete" | null>(
    result === "failed" || result === "incomplete" ? result : null,
  );

  useEffect(() => {
    void getCalendar().then(setLink, () => undefined);
  }, []);

  const act = async (work: () => Promise<void>) => {
    setIsBusy(true);
    setProblem(null);
    try {
      await work();
    } catch {
      setProblem("failed");
    } finally {
      setIsBusy(false);
    }
  };

  if (!link?.is_available) return null;
  return (
    <section className="stack">
      <h2 className="card__title">{words.title}</h2>
      {link.is_connected ? (
        <>
          <p role="status">{words.connected(link.email)}</p>
          <button
            type="button"
            className="button button--quiet"
            disabled={isBusy}
            onClick={() =>
              void act(async () => {
                await disconnect();
                setLink({ ...link, is_connected: false, email: null });
              })
            }
          >
            {words.disconnect}
          </button>
        </>
      ) : (
        <>
          <p className="note">{words.why}</p>
          {problem && (
            <p className="note note--problem" role="alert">
              {words[problem]}
            </p>
          )}
          <button
            type="button"
            className="button button--main"
            disabled={isBusy}
            onClick={() =>
              void act(async () => {
                const { url } = await startConnecting();
                window.location.assign(url);
              })
            }
          >
            {words.connect}
          </button>
        </>
      )}
    </section>
  );
}
