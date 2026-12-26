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
  /** out_of_times: nothing left suits both, and the asker can let the agents look further. */
  state: "asking" | "agreed" | "none_suited" | "out_of_times" | "cancelled" | "over";
  /** The agreed time that was given up, when the call was moved or cancelled. */
  moved_from: string | null;
  /** Goes up each time the agents offer new times. */
  round: number;
  /** Other times were turned down before these. */
  is_again: boolean;
  /** Your agent may agree with this person by itself. Never true for the asker. */
  agent_may_agree: boolean;
  options: string[];
  chosen_start: string | null;
  join_url: string | null;
  thought: ThoughtView | null;
  thought_id: string | null;
}

/** Other times for a call. The agreed time stands until they say yes. */
export interface MoveCard {
  kind: "move";
  nickname: string;
  /** The agreed time. Null while they are still being asked. */
  start: string | null;
  /** Empty when nothing else suits both. */
  options: string[];
}

export interface CancelCard {
  kind: "cancel";
  nickname: string;
  has_app: boolean;
  start: string | null;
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
  | "daily_limit"
  | "no_call"
  | "left_alone";

export type Card =
  | WhoCard
  | PlanCard
  | { kind: "no_times"; nickname: string }
  | CallCard
  | MomentCard
  | MoveCard
  | CancelCard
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

/** With null, none of the times suit, and the two agents look for others. */
export const answerMoment = (momentId: string, start: string | null, round: number) =>
  send<void>(`/v1/moments/${momentId}/answer`, "POST", { start, round });

export const declineMoment = (momentId: string) =>
  request<void>(`/v1/moments/${momentId}/decline`, { method: "POST" });

/** Lets the agents look past the days you first gave. */
export const lookLater = (momentId: string) =>
  request<void>(`/v1/moments/${momentId}/later`, { method: "POST" });

/** Lets your agent agree with this person by itself, or takes that back. */
export const letAgentAgree = (momentId: string, isAllowed: boolean) =>
  request<void>(`/v1/moments/${momentId}/allow`, { method: isAllowed ? "PUT" : "DELETE" });

export const addMeetLink = (momentId: string, url: string) =>
  send<void>(`/v1/moments/${momentId}/meet-link`, "PUT", { url });
