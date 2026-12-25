import { useState } from "react";
import "../../voice/voice.css";
import { DEMO_PEOPLE } from "./session";
import { useAuthWords } from "./words";

interface Props {
  isDemo: boolean;
  hasFailed: boolean;
  onSignIn: (person?: string) => Promise<void>;
}

export function SignInScreen({ isDemo, hasFailed, onSignIn }: Props) {
  const words = useAuthWords();
  const [isBusy, setIsBusy] = useState(false);
  const [failedNow, setFailedNow] = useState(false);

  const signIn = async (person?: string) => {
    setIsBusy(true);
    setFailedNow(false);
    try {
      await onSignIn(person);
    } catch {
      setFailedNow(true);
      setIsBusy(false);
    }
  };

  return (
    <main className="screen screen--center">
      <div className="stack">
        <h1 className="title">{words.welcome}</h1>
        <p className="note">{words.welcomeBody}</p>
      </div>
      {(failedNow || hasFailed) && !isBusy && (
        <p className="note note--problem" role="alert">
          {words.signInFailed}
        </p>
      )}
      {isDemo ? (
        <div className="stack">
          {DEMO_PEOPLE.map((person) => (
            <button
              key={person.id}
              type="button"
              className="button button--main"
              disabled={isBusy}
              onClick={() => void signIn(person.id)}
            >
              {words.tryAs(person.name)}
            </button>
          ))}
          <p className="note">{words.demoNote}</p>
        </div>
      ) : (
        <button
          type="button"
          className="button button--main"
          disabled={isBusy}
          onClick={() => void signIn()}
        >
          {words.google}
        </button>
      )}
    </main>
  );
}
