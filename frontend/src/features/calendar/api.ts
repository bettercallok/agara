import { request } from "../../voice/http";

export interface CalendarLink {
  /** False when this server has no Google client. */
  is_available: boolean;
  is_connected: boolean;
  email: string | null;
}

export const getCalendar = () => request<CalendarLink>("/v1/calendar");
export const startConnecting = () =>
  request<{ url: string }>("/v1/calendar/connect", { method: "POST" });
export const disconnect = () => request<void>("/v1/calendar", { method: "DELETE" });
