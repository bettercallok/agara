import { useState } from "react";
import "../../voice/voice.css";
import "./thoughts.css";
import { useOutbox } from "../../voice/useOutbox";
import { useWords } from "../../voice/words";
import { type Person, type Thought, THOUGHTS_PATH } from "./api";
import { Compose } from "./Compose";
import { Replies } from "./Replies";
import { SentThought } from "./SentThought";

interface RecordScreenProps {
  person: Person;
  myName: string;
}

type Step = { name: "compose" } | { name: "kept" } | { name: "sent"; thought: Thought };

/** The whole of /thought/new: make a thought, send its link, and hear what comes back. */
export function RecordScreen({ person, myName }: RecordScreenProps) {
  const words = useWords();
  const [step, setStep] = useState<Step>({ name: "compose" });

  useOutbox<Thought>(THOUGHTS_PATH, (delivered) => {
    const thought = delivered.map((sent) => sent.answer).findLast((t) => t.person_id === person.id);
    if (thought) setStep({ name: "sent", thought });
  });

  return (
    <main className="screen">
      {step.name === "compose" && (
        <Compose
          person={person}
          onKept={() => setStep({ name: "kept" })}
          onReady={(thought) => setStep({ name: "sent", thought })}
        />
      )}
      {step.name === "kept" && (
        <div className="stack" role="status">
          <h1 className="title">{words.compose.keptTitle}</h1>
          <p className="note">{words.compose.keptBody}</p>
        </div>
      )}
      {step.name === "sent" && (
        <SentThought
          key={step.thought.id}
          initial={step.thought}
          person={person}
          myName={myName}
          onAnother={() => setStep({ name: "compose" })}
        />
      )}
      <Replies person={person} myName={myName} />
    </main>
  );
}
