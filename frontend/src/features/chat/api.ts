import { request } from "../../voice/http";
import type { ThoughtView } from "../../voice/thought";

export const CHAT_PATH = "/v1/chat/messages";

export interface WhoCard {
  kind: "who";
  why: "nobody_named" | "not_in_circle" | "not_heard" | "no_answer" | "daily_limit";
  name_said: string | null;
  people: { person_id: string; nickname: string }[];
}

/** What the agent understood. Nothing is sent before the person says yes. */
export interface PlanCard {
  kind: "plan";
  nickname: string;
  /** It reaches their own chat. Otherwise it goes by WhatsApp. */
  has_app: boolean;
  minutes: number | null;
  /** Times to offer. Empty when only a thought is sent. */
  options: string[];
  words_to_send: string | null;
  voice_url: string | null;
  voice_ms: number | null;
  voice_words: string | null;
}

export interface CallCard {
  kind: "call";
  nickname: string;
  phone: string | null;
  best_time: string | null;
}

/** A request to talk, as this person sees it. */
export interface MomentCard {
  kind: "moment";
  moment_id: string;
  nickname: string;
  is_mine: boolean;
  has_app: boolean;
  minutes: number;
  way: "meet" | "phone";
  state: "asking" | "agreed" | "none_suited" | "over";
  options: string[];
  chosen_start: string | null;
  join_url: string | null;
  thought: ThoughtView | null;
  thought_id: string | null;
}

export interface ThoughtCard {
  kind: "thought";
  nickname: string;
  is_mine: boolean;
  has_app: boolean;
  thought: ThoughtView;
  thought_id: string | null;
}

export interface ReminderLine {
  reminder_id: string;
  what: string;
  /** Null when they said no time. */
  at: string | null;
  state: "pending" | "fired" | "done" | "cancelled";
}

export interface ReminderCard extends ReminderLine {
  kind: "reminder";
  /** It is time. Otherwise it was only just kept. */
  is_due: boolean;
}

export interface CalendarCard {
  kind: "calendar";
  state: "found" | "not_connected" | "unavailable";
  start: string;
  end: string;
  events: { title: string; start: string; end: string; all_day: boolean }[];
}

export type HelpWhy =
  | "not_understood"
  | "nobody_yet"
  | "time_passed"
  | "not_heard"
  | "no_answer"
  | "daily_limit";

export type Card =
  | WhoCard
  | PlanCard
  | { kind: "no_times"; nickname: string }
  | CallCard
  | MomentCard
  | ThoughtCard
  | ReminderCard
  | { kind: "reminders"; reminders: ReminderLine[] }
  | CalendarCard
  | { kind: "help"; why: HelpWhy };

export interface Message {
  id: string;
  author: "me" | "agent";
  words: string | null;
  voice_url: string | null;
  duration_ms: number | null;
  /** Null when what it was about is gone. */
  card: Card | null;
  created_at: string;
}

const send = <T>(path: string, method: "POST" | "PUT", body: unknown) =>
  request<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export const listMessages = () => request<Message[]>(CHAT_PATH);

export const listNewer = (than: string) =>
  request<Message[]>(`${CHAT_PATH}?since=${encodeURIComponent(than)}`);

export const getMessage = (id: string) => request<Message>(`${CHAT_PATH}/${id}`);

export const choosePerson = (id: string, personId: string) =>
  send<Message>(`${CHAT_PATH}/${id}/person`, "POST", { person_id: personId });

/** Without words, the voice note from the chat is sent. */
export const sayYes = (id: string, words: string | null) =>
  send<Message>(`${CHAT_PATH}/${id}/yes`, "POST", { words });

export const answerMoment = (momentId: string, start: string | null) =>
  send<void>(`/v1/moments/${momentId}/answer`, "POST", { start });

export const addMeetLink = (momentId: string, url: string) =>
  send<void>(`/v1/moments/${momentId}/meet-link`, "PUT", { url });
