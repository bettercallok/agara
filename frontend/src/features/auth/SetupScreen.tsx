import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import "../../voice/voice.css";
import "./auth.css";
import { HttpError } from "../../voice/http";
import { CalendarSection } from "../calendar/CalendarSection";
import type { Gender, Me, Setup } from "./api";
import { DEMO_PEOPLE } from "./session";
import { useAuthWords } from "./words";

/** In their own script, so people can find theirs before the app speaks it. */
const LANGUAGES = {
  "en-IN": "English",
  "hi-IN": "हिन्दी",
  "bn-IN": "বাংলা",
  "gu-IN": "ગુજરાતી",
  "kn-IN": "ಕನ್ನಡ",
  "ml-IN": "മലയാളം",
  "mr-IN": "मराठी",
  "od-IN": "ଓଡ଼ିଆ",
  "pa-IN": "ਪੰਜਾਬੀ",
  "ta-IN": "தமிழ்",
  "te-IN": "తెలుగు",
};

interface Props {
  me: Me;
  onSave: (setup: Setup) => Promise<void>;
  onSignOut: () => Promise<void>;
}

/** Sets up your agent the first time, and changes it later. */
export function SetupScreen({ me, onSave, onSignOut }: Props) {
  const words = useAuthWords();
  const isFirstTime = me.account === null;
  const draftKey = `agara-setup-${me.user_id}`;
  const [setup, setSetup] = useState<Setup>(() => (isFirstTime && readDraft(draftKey)) || start(me));
  const [isSaving, setIsSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    // A phone may drop the page while they look something up. Nothing typed is lost.
    if (isFirstTime) sessionStorage.setItem(draftKey, JSON.stringify(setup));
  }, [draftKey, isFirstTime, setup]);

  const change = (changes: Partial<Setup>) => setSetup((before) => ({ ...before, ...changes }));

  const attempt = async (work: () => Promise<void>) => {
    setIsSaving(true);
    setProblem(null);
    try {
      await work();
      sessionStorage.removeItem(draftKey);
    } catch (error) {
      setProblem((error instanceof HttpError && error.message) || words.failed);
      setIsSaving(false);
    }
  };

  const save = (event: FormEvent) => {
    event.preventDefault();
    void attempt(() => onSave({ ...setup, phone: setup.phone?.trim() || null }));
  };

  return (
    <main className="screen">
      <div className="stack">
        <h1 className="title">{isFirstTime ? words.setUp : words.settings}</h1>
        {isFirstTime && <p className="note">{words.setUpBody}</p>}
      </div>
      <form className="setup" onSubmit={save}>
        <Field label={words.name}>
          <input
            required
            maxLength={40}
            autoComplete="name"
            value={setup.name}
            onChange={(event) => change({ name: event.target.value })}
          />
        </Field>
        <Field label={words.agentName} note={words.agentNameNote}>
          <input
            required
            maxLength={24}
            autoComplete="off"
            value={setup.agent_name}
            onChange={(event) => change({ agent_name: event.target.value })}
          />
        </Field>
        <Field label={words.language}>
          <select
            value={setup.language}
            onChange={(event) => change({ language: event.target.value })}
          >
            {Object.entries(LANGUAGES).map(([code, name]) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </select>
        </Field>
        <Field label={words.gender} note={words.genderNote}>
          <select
            value={setup.gender ?? ""}
            onChange={(event) => change({ gender: (event.target.value || null) as Gender | null })}
          >
            <option value="">{words.notSaid}</option>
            <option value="Female">{words.female}</option>
            <option value="Male">{words.male}</option>
          </select>
        </Field>
        <Field label={words.phone} note={words.phoneNote}>
          <input
            type="tel"
            autoComplete="tel"
            placeholder="+91 98765 43210"
            value={setup.phone ?? ""}
            onChange={(event) => change({ phone: event.target.value })}
          />
        </Field>
        <fieldset className="setup__quiet">
          <legend>{words.quiet}</legend>
          <p className="note">{words.quietNote}</p>
          <div className="setup__times">
            <Field label={words.from}>
              <input
                type="time"
                required
                value={setup.quiet_from}
                onChange={(event) => change({ quiet_from: event.target.value })}
              />
            </Field>
            <Field label={words.until}>
              <input
                type="time"
                required
                value={setup.quiet_until}
                onChange={(event) => change({ quiet_until: event.target.value })}
              />
            </Field>
          </div>
        </fieldset>
        <Field label={words.timeZone}>
          <select
            value={setup.time_zone}
            onChange={(event) => change({ time_zone: event.target.value })}
          >
            {timeZones(setup.time_zone).map((zone) => (
              <option key={zone} value={zone}>
                {zone.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </Field>
        {isFirstTime && (
          <label className="setup__agree">
            <input
              type="checkbox"
              required
              checked={setup.agrees_to_sarvam}
              onChange={(event) => change({ agrees_to_sarvam: event.target.checked })}
            />
            <span>{words.agree}</span>
          </label>
        )}
        {problem && (
          <p className="note note--problem" role="alert">
            {problem}
          </p>
        )}
        <button type="submit" className="button button--main" disabled={isSaving}>
          {isFirstTime ? words.finish : words.save}
        </button>
      </form>
      {!isFirstTime && <CalendarSection />}
      <button
        type="button"
        className="button button--plain"
        disabled={isSaving}
        onClick={() => void attempt(onSignOut)}
      >
        {words.signOut}
      </button>
    </main>
  );
}

function Field({ label, note, children }: { label: string; note?: string; children: ReactNode }) {
  return (
    <label className="setup__field">
      <span className="setup__label">{label}</span>
      {children}
      {note && <span className="note">{note}</span>}
    </label>
  );
}

function start(me: Me): Setup {
  if (me.account) {
    return {
      ...me.account,
      quiet_from: me.account.quiet_from.slice(0, 5),
      quiet_until: me.account.quiet_until.slice(0, 5),
      agrees_to_sarvam: true,
    };
  }
  const spoken = navigator.language.split("-")[0];
  return {
    name: me.suggested_name || DEMO_PEOPLE.find((person) => person.id === me.user_id)?.name || "",
    agent_name: "",
    language: Object.keys(LANGUAGES).find((code) => code.split("-")[0] === spoken) ?? "en-IN",
    gender: null,
    phone: null,
    time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    quiet_from: "22:00",
    quiet_until: "08:00",
    agrees_to_sarvam: false,
  };
}

function readDraft(key: string): Setup | null {
  const kept = sessionStorage.getItem(key);
  return kept ? (JSON.parse(kept) as Setup) : null;
}

/** Older browsers have no list, and some list a zone under another name than their own. */
function timeZones(mine: string): string[] {
  return [...new Set([mine, ...(Intl.supportedValuesOf?.("timeZone") ?? [])])].sort();
}
