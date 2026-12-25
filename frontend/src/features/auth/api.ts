import { request } from "../../voice/http";

export interface Login {
  is_demo: boolean;
  supabase_url: string;
  supabase_key: string;
}

export type Gender = "Male" | "Female";

export interface Account {
  name: string;
  agent_name: string;
  language: string;
  gender: Gender | null;
  phone: string | null;
  time_zone: string;
  /** As in 22:00:00. */
  quiet_from: string;
  quiet_until: string;
}

export type Setup = Account & { agrees_to_sarvam: boolean };

export interface Me {
  user_id: string;
  suggested_name: string;
  /** Empty until they finish setting up. */
  account: Account | null;
}

export const getLogin = () => request<Login>("/v1/login");
export const getMe = () => request<Me>("/v1/me");
export const saveMe = (setup: Setup) =>
  request<Me>("/v1/me", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(setup),
  });
