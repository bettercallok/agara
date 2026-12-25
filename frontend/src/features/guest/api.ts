import { request } from "../../voice/http";
import type { ThoughtView } from "../../voice/thought";

/** The question that came with the thought: when can we talk? */
export interface GuestMoment {
  minutes: number;
  /** Times still on offer. Empty once it is settled, or once they have all passed. */
  options: string[];
  chosen_start: string | null;
  none_suited: boolean;
  join_url: string | null;
}

export interface GuestThought extends ThoughtView {
  from_name: string;
  from_photo_url: string | null;
  /** Only when the sender chose to share it on this link. */
  from_phone: string | null;
  nickname: string;
  listener_language: string;
  sent_at: string;
  replied: boolean;
  moment: GuestMoment | null;
}

export const openThought = (token: string) =>
  request<GuestThought>(`/v1/guest/${encodeURIComponent(token)}`);

/** Chooses a time, or null when none of them suits. Answers with how things stand now. */
export const answerTime = (token: string, start: string | null) =>
  request<GuestMoment>(`/v1/guest/${encodeURIComponent(token)}/time`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ start }),
  });

export const replyPath = (token: string) => `/v1/guest/${encodeURIComponent(token)}/reply`;
