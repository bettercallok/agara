import { Player } from "./Player";
import type { ThoughtView } from "./thought";
import { useWords } from "./words";

interface ThoughtContentProps {
  thought: ThoughtView;
  from: string;
  renew: () => Promise<ThoughtView>;
}

/** The real voice or photo first, then the words in the listener's language. */
export function ThoughtContent({ thought, from, renew }: ThoughtContentProps) {
  const words = useWords();
  const { translation, words: exact } = thought;
  const shown = translation ?? exact;
  const shownLanguage = translation ? thought.listener_language : thought.words_language;

  return (
    <>
      {thought.voice_url && (
        <Player
          src={thought.voice_url}
          label={words.thought.listenTo(from)}
          durationMs={thought.duration_ms}
          renew={async () => (await renew()).voice_url}
        />
      )}
      {thought.photo_url && (
        <img className="letter__photo" src={thought.photo_url} alt={words.thought.photoFrom(from)} />
      )}
      {shown && (
        <div className="stack">
          {translation && (
            <p className="letter__language">
              {words.thought.inLanguage(languageName(words.languageNames, shownLanguage))}
            </p>
          )}
          <p className="letter__words" lang={shownLanguage ?? undefined}>
            {shown}
          </p>
        </div>
      )}
      {thought.words_state === "pending" && !thought.can_retry && (
        <p className="note" role="status">
          {words.thought.findingWords}
        </p>
      )}
      {thought.read_aloud_url && (
        <div className="stack">
          <Player
            src={thought.read_aloud_url}
            label={words.thought.readAloud}
            look="quiet"
            renew={async () => (await renew()).read_aloud_url}
          />
          <p className="note">{words.thought.computerVoice(from)}</p>
        </div>
      )}
      {translation && exact && (
        <details className="letter__original">
          <summary>{words.thought.exactWords(from)}</summary>
          <p lang={thought.words_language ?? undefined}>{exact}</p>
        </details>
      )}
    </>
  );
}

export function languageName(names: Record<string, string>, code: string | null): string {
  return (code && names[code]) || names["en-IN"] || "English";
}
