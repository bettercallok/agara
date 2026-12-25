import { request } from "../../voice/http";
import type { ThoughtView } from "../../voice/thought";

export interface GuestThought extends ThoughtView {
  from_name: string;
  from_photo_url: string | null;
  /** Only when the sender chose to share it on this link. */
  from_phone: string | null;
  nickname: string;
  listener_language: string;
  sent_at: string;
  replied: boolean;
}

export const openThought = (token: string) =>
  request<GuestThought>(`/v1/guest/${encodeURIComponent(token)}`);

export const replyPath = (token: string) => `/v1/guest/${encodeURIComponent(token)}/reply`;
