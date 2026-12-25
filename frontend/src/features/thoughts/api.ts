import { request } from "../../voice/http";
import type { ThoughtView } from "../../voice/thought";

export const THOUGHTS_PATH = "/v1/thoughts";

export interface Person {
  id: string;
  nickname: string;
  language: string;
}

export interface Thought extends ThoughtView {
  id: string;
  person_id: string;
  from_side: "me" | "them";
  reply_to: string | null;
  sent_at: string | null;
  opened_at: string | null;
  created_at: string;
}

export interface Share {
  url: string;
  whatsapp_url: string;
  /** WhatsApp opens on this person's chat, so there is nobody to pick. */
  opens_chat: boolean;
  /** Your own number, if your profile has one you could share. */
  my_phone: string | null;
}

const one = (id: string) => `${THOUGHTS_PATH}/${id}`;

export const getThought = (id: string) => request<Thought>(one(id));

export const listThoughts = (personId: string) =>
  request<Thought[]>(`${THOUGHTS_PATH}?person_id=${personId}`);

export const shareThought = (id: string) => request<Share>(`${one(id)}/link`, { method: "POST" });

export const stopSharing = (id: string) => request<void>(`${one(id)}/link`, { method: "DELETE" });

export const sharePhone = (id: string, isShared: boolean) =>
  request<void>(`${one(id)}/link`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ share_phone: isShared }),
  });

export const tryWordsAgain = (id: string) =>
  request<Thought>(`${one(id)}/words`, { method: "POST" });

export const markOpened = (id: string) =>
  request<Thought>(`${one(id)}/opened`, { method: "POST" });

export const correctWords = (id: string, words: string) =>
  request<Thought>(one(id), {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ words }),
  });
