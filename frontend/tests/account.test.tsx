import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { App } from "../src/App";
import type { Me } from "../src/features/auth/api";
import type { CalendarLink } from "../src/features/calendar/api";
import { sendOrKeep, setOutboxOwner, waiting } from "../src/voice/outbox";
import { json } from "./media";

const OM = "00000000-0000-4000-8000-000000000001";

const account = {
  name: "Om",
  agent_name: "Mitra",
  language: "en-IN",
  gender: null,
  phone: null,
  time_zone: "Asia/Kolkata",
  quiet_from: "22:00:00",
  quiet_until: "08:00:00",
};

let me: Me;
let meStatus: number;
let calendar: CalendarLink;
let fetch: ReturnType<typeof stubBackend>;

function stubBackend() {
  return vi.fn(async (path: string, init: RequestInit = {}) => {
    if (path === "/v1/login") return json({ is_demo: true, supabase_url: "", supabase_key: "" });
    if (path === "/v1/me") {
      if (meStatus !== 200) return json({ detail: "No" }, meStatus);
      if (init.method === "PUT") me = { ...me, account: { ...account, ...JSON.parse(String(init.body)) } };
      return json(me);
    }
    if (path === "/v1/calendar") {
      if (init.method === "DELETE") return new Response(null, { status: 204 });
      return json(calendar);
    }
    return json([]);
  });
}

beforeEach(() => {
  sessionStorage.clear();
  me = { user_id: OM, suggested_name: "", account: null };
  meStatus = 200;
  calendar = { is_available: true, is_connected: false, email: null };
  fetch = stubBackend();
  vi.stubGlobal("fetch", fetch);
});

const open = (path = "/") =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );

const puts = () => fetch.mock.calls.filter(([, init]) => init?.method === "PUT");

test("sign in, set up the agent, and land in its chat", async () => {
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Try it as Om" }));
  await userEvent.type(await screen.findByLabelText(/Your agent's name/), "Mitra");
  await userEvent.click(screen.getByRole("checkbox"));
  await userEvent.click(screen.getByRole("button", { name: "Start talking" }));

  expect(await screen.findByRole("heading", { name: "Mitra" })).toBeTruthy();
  const [, init] = puts()[0]!;
  expect(init!.headers).toMatchObject({ "X-Demo-User": OM });
  expect(JSON.parse(String(init!.body))).toMatchObject({
    name: "Om",
    agent_name: "Mitra",
    phone: null,
    quiet_from: "22:00",
    agrees_to_sarvam: true,
  });
});

test("nothing is saved without agreeing to Sarvam", async () => {
  sessionStorage.setItem("agara-demo-user", OM);
  open();
  await userEvent.type(await screen.findByLabelText(/Your agent's name/), "Mitra");
  await userEvent.click(screen.getByRole("button", { name: "Start talking" }));
  expect(puts()).toHaveLength(0);
});

test("a refresh keeps what was typed", async () => {
  sessionStorage.setItem("agara-demo-user", OM);
  const first = open();
  await userEvent.type(await screen.findByLabelText(/Your agent's name/), "Mit");
  first.unmount();
  open();
  expect(await screen.findByLabelText(/Your agent's name/)).toHaveProperty("value", "Mit");
});

test("settings show what is saved, and can sign out", async () => {
  sessionStorage.setItem("agara-demo-user", OM);
  me.account = account;
  open("/settings");
  expect(await screen.findByLabelText("From")).toHaveProperty("value", "22:00");
  expect(screen.queryByRole("checkbox")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("button", { name: "Try it as Riya" })).toBeTruthy();
  expect(sessionStorage.getItem("agara-demo-user")).toBeNull();
});

test("a login the backend refuses goes back to signing in", async () => {
  sessionStorage.setItem("agara-demo-user", OM);
  meStatus = 401;
  open();
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent",
    "You're not signed in. Please try again.",
  );
});

test("a broken server offers to try again", async () => {
  sessionStorage.setItem("agara-demo-user", OM);
  me.account = account;
  meStatus = 503;
  open();
  const again = await screen.findByRole("button", { name: "Try again" });
  meStatus = 200;
  await userEvent.click(again);
  expect(await screen.findByRole("heading", { name: "Mitra" })).toBeTruthy();
});

test("words that wait belong to whoever said them, and survive an expired login", async () => {
  setOutboxOwner("om");
  vi.stubGlobal("fetch", vi.fn(async () => json({ detail: "Please sign in again." }, 401)));
  expect(await sendOrKeep({ path: "/mine", fields: { text: "hi" } })).toBe("kept");
  setOutboxOwner("riya");
  expect(await waiting("/mine")).toEqual([]);
  setOutboxOwner("om");
  await waitFor(async () => expect(await waiting("/mine")).toHaveLength(1));
});

test("settings connect a calendar, and say when Google was not given enough", async () => {
  sessionStorage.setItem("agara-demo-user", OM);
  me.account = account;
  open("/settings?calendar=incomplete");
  expect(await screen.findByRole("button", { name: "Connect Google Calendar" })).toBeTruthy();
  expect(screen.getByRole("alert").textContent).toContain("both calendar boxes");
});

test("a connected calendar can be taken away", async () => {
  sessionStorage.setItem("agara-demo-user", OM);
  me.account = account;
  calendar = { is_available: true, is_connected: true, email: "om@example.com" };
  open("/settings?calendar=connected");
  expect(await screen.findByText("Connected as om@example.com")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Disconnect" }));
  expect(await screen.findByRole("button", { name: "Connect Google Calendar" })).toBeTruthy();
});
