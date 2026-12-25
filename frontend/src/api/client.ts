/**
 * Minimal API client.
 *
 * TODO(akshat): replace with your OpenAPI-generated types + client. The
 * shape below mirrors the backend Pydantic models for the routes Gauravi
 * owns: /nudges, /calls, /reminders, /actions, /agent/chat.
 */

import { signedIn } from "../voice/http";

const BASE = ""; // vite proxies to :8000

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(await signedIn()), ...init?.headers },
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText} ${text}`);
  }
  return (await res.json()) as T;
}

// ---- types mirror backend models/*.py ----

export type NudgeState = "pending" | "opened" | "acted" | "dismissed";
export interface NudgeView {
  id: string;
  person_name: string;
  reason: string;
  created_at: string;
  state: NudgeState;
}

export type CallChannel = "phone" | "whatsapp";
export interface StartCallResponse {
  call_id: string;
  link: string;
}
export interface CallLog {
  id: string;
  owner_id: string;
  person_id: string;
  person_name: string;
  channel: CallChannel;
  started_at: string;
  talked: boolean | null;
}

export interface ChatCard {
  action_id: string;
  confirm_text: string;
}
export interface ChatResponse {
  reply: string;
  card: ChatCard | null;
}

export type ActionState = "proposed" | "confirmed" | "expired" | "rejected";
export interface ConfirmResponse {
  id: string;
  state: ActionState;
  result: Record<string, unknown> | null;
}

// ---- endpoints ----

export const api = {
  nudges: {
    get: (id: string) => req<NudgeView>(`/nudges/${id}`),
    list: () => req<NudgeView[]>("/nudges"),
  },
  calls: {
    start: (body: {
      person_id: string;
      person_name: string;
      channel: CallChannel;
      phone: string;
      nudge_id?: string | null;
    }) =>
      req<StartCallResponse>("/calls", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    record: (callId: string, talked: boolean) =>
      req<CallLog>(`/calls/${callId}`, {
        method: "PATCH",
        body: JSON.stringify({ talked }),
      }),
  },
  agent: {
    chat: (text: string, language = "en") =>
      req<ChatResponse>("/agent/chat", {
        method: "POST",
        body: JSON.stringify({ text, language }),
      }),
  },
  actions: {
    confirm: (id: string) =>
      req<ConfirmResponse>(`/actions/${id}/confirm`, { method: "POST" }),
    reject: (id: string) =>
      req<ConfirmResponse>(`/actions/${id}/reject`, { method: "POST" }),
  },
};
