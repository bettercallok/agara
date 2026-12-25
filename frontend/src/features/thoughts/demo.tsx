/** Opens the record screen on its own at /record.html, until the shared app has its routes. */
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { request } from "../../voice/http";
import type { Person } from "./api";
import { RecordScreen } from "./RecordScreen";

function Demo() {
  const [people, setPeople] = useState<Person[]>([]);
  const [chosen, setChosen] = useState<Person | null>(null);
  const [isMissedCall, setIsMissedCall] = useState(false);
  useEffect(() => {
    void request<Person[]>("/v1/people").then(setPeople);
  }, []);

  if (chosen) {
    return <RecordScreen person={chosen} myName="Om" missedCall={isMissedCall ? {} : undefined} />;
  }
  return (
    <main className="screen">
      <h1 className="title">Who are you thinking of?</h1>
      <label className="tick">
        <input
          type="checkbox"
          checked={isMissedCall}
          onChange={(event) => setIsMissedCall(event.target.checked)}
        />
        <span>I just called, and they didn't pick up</span>
      </label>
      <div className="people">
        {people.map((person) => (
          <button
            key={person.id}
            type="button"
            className="button button--quiet"
            onClick={() => setChosen(person)}
          >
            {person.nickname}
          </button>
        ))}
      </div>
    </main>
  );
}

const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <Demo />
    </StrictMode>,
  );
}
