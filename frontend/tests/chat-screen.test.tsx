import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, test, vi } from "vitest";
import type { Card, Message, MomentCard, PlanCard } from "../src/features/chat/api";
import { ChatScreen } from "../src/features/chat/ChatScreen";
import { flush } from "../src/voice/outbox";
import { json } from "./media";

const [SUNDAY, MONDAY] = ["2026-12-27T13:30:00Z", "2026-12-28T13:30:00Z"] as const;
const TIMES = [SUNDAY, MONDAY];

const plan = (changes: Partial<PlanCard> = {}): PlanCard => ({
  kind: "plan",
  nickname: "Riya",
  has_app: true,
  minutes: 20,
  options: TIMES,
  words_to_send: null,
  voice_url: null,
  voice_ms: null,
  voice_words: null,
  ...changes,
});

const moment = (changes: Partial<MomentCard> = {}): MomentCard => ({
  kind: "moment",
  moment_id: "m1",
  nickname: "Riya",
  is_mine: true,
  has_app: true,
  minutes: 20,
  way: "meet",
  state: "asking",
  round: 1,
  is_again: false,
  agent_may_agree: false,
  moved_from: null,
  options: TIMES,
  chosen_start: null,
  join_url: null,
  thought: null,
  thought_id: "t1",
  ...changes,
});

const agent = (card: Card | null, id = "a1"): Message => ({
  id,
  author: "agent",
  words: null,
  voice_url: null,
  duration_ms: null,
  card,
  created_at: "2026-12-26T10:00:00Z",
});

const me = (words: string): Message => ({ ...agent(null, "u1"), author: "me", words });

/** A small stand-in for the backend: a list of messages, and a note of every call. */
function serve(messages: Message[], routes: Record<string, (body: string) => Response> = {}) {
  const chat = { messages, calls: [] as string[], bodies: [] as unknown[] };
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    chat.calls.push(key);
    if (key === "GET /v1/chat/messages") return json(chat.messages);
    if (key.startsWith("GET /v1/chat/messages?since=")) return json([]);
    const body = init?.body instanceof FormData ? "" : String(init?.body ?? "");
    if (body) chat.bodies.push(JSON.parse(body));
    const answer = routes[key];
    if (!answer) throw new Error(`no route for ${key}`);
    return answer(body);
  });
  return chat;
}

beforeEach(async () => {
  // Nothing may wait on this phone from an earlier test.
  vi.stubGlobal("fetch", async () => json([]));
  await flush("/v1/chat/messages");
});

const button = (name: string | RegExp) => screen.getByRole("button", { name });

test("a sentence becomes a plan, and nothing is sent before the yes", async () => {
  const chat = serve([], {
    "POST /v1/chat/messages": () => {
      chat.messages = [me("Riya se baat karni hai"), agent(plan())];
      return json(chat.messages, 201);
    },
    "POST /v1/chat/messages/a1/yes": () => {
      chat.messages = [me("Riya se baat karni hai"), agent(moment())];
      return json(chat.messages[1]);
    },
  });
  render(<ChatScreen />);
  fireEvent.click(await screen.findByRole("button", { name: "Dadi se Sunday ko baat karni hai" }));
  expect(screen.getByLabelText("Your message")).toHaveProperty(
    "value",
    "Dadi se Sunday ko baat karni hai",
  );
  fireEvent.click(button("Send"));

  await screen.findByText("Ask Riya for 20 minutes?");
  expect(screen.getByText(/27 December/)).toBeTruthy();
  expect(chat.calls.some((call) => call.endsWith("/yes"))).toBe(false);

  fireEvent.click(button("Yes, ask Riya"));
  await screen.findByText("Riya has your question");
  expect(chat.bodies).toEqual([{ words: "When can we talk? Pick a time that suits you." }]);
});

test("a voice note is sent as it is, unless they choose to write", async () => {
  const note = { voice_url: "/v1/files/note.webm?sig=1", voice_ms: 4000, voice_words: "Riya se baat" };
  const chat = serve([agent(plan(note))], {
    "POST /v1/chat/messages/a1/yes": () => json(agent(moment())),
  });
  render(<ChatScreen />);
  await screen.findByText("Riya will hear this:");
  expect(screen.getByText("Riya se baat")).toBeTruthy();
  fireEvent.click(button("Write a line instead"));
  expect(screen.getByText("Riya will get this:")).toBeTruthy();
  fireEvent.click(button("Send my voice note instead"));
  fireEvent.click(button("Yes, ask Riya"));
  await waitFor(() => expect(chat.bodies).toEqual([{ words: null }]));
});

test("a thought needs words before it can be sent", async () => {
  serve([agent(plan({ minutes: null, options: [] }))]);
  render(<ChatScreen />);
  await screen.findByText("Send this to Riya?");
  expect(button("Yes, send it to Riya")).toHaveProperty("disabled", true);
  fireEvent.change(screen.getByRole("textbox", { name: "Riya will get this:" }), {
    target: { value: "I'm home" },
  });
  expect(button("Yes, send it to Riya")).toHaveProperty("disabled", false);
});

test("a tap on a name answers who is meant", async () => {
  const who: Card = {
    kind: "who",
    why: "not_in_circle",
    name_said: "Rahul",
    people: [
      { person_id: "p1", nickname: "Dadi" },
      { person_id: "p2", nickname: "Riya" },
    ],
  };
  const chat = serve([agent(who)], {
    "POST /v1/chat/messages/a1/person": () => {
      chat.messages = [agent(plan())];
      return json(chat.messages[0]);
    },
  });
  render(<ChatScreen />);
  await screen.findByText("I don't know Rahul yet. Who do you mean?");
  fireEvent.click(button("Riya"));
  await screen.findByText("Ask Riya for 20 minutes?");
  expect(chat.bodies).toEqual([{ person_id: "p2" }]);
});

test("someone who was asked hears why, and taps a time", async () => {
  const thought = {
    kind: "voice" as const,
    voice_url: "/v1/files/note.webm?sig=1",
    duration_ms: 4000,
    photo_url: null,
    words: "Riya se baat karni hai",
    words_language: "hi-IN",
    translation: "I want to talk to Riya",
    listener_language: "en-IN",
    read_aloud_url: null,
    words_state: "ready" as const,
  };
  const incoming = moment({ nickname: "Om", is_mine: false, thought, thought_id: null });
  const chat = serve([agent(incoming)], {
    "POST /v1/moments/m1/answer": () => {
      const agreed = moment({ ...incoming, state: "agreed", chosen_start: MONDAY });
      chat.messages = [agent(agreed), agent(agreed, "a2")];
      return new Response(null, { status: 204 });
    },
  });
  render(<ChatScreen />);
  await screen.findByText("Om wants to talk to you for 20 minutes");
  expect(button(/Listen to Om/)).toBeTruthy();
  expect(screen.getByText("I want to talk to Riya")).toBeTruthy();
  fireEvent.click(button(/28 December/));

  await screen.findByText("You and Om will talk");
  expect(chat.bodies).toEqual([{ start: MONDAY, round: 1 }]);
  // The first card steps back, so the time is shown once.
  expect(screen.getByText("Your request with Om")).toBeTruthy();
});

test("an agreed call has a link to join, or a place to paste one", async () => {
  const agreed = moment({ state: "agreed", chosen_start: SUNDAY });
  const link = "https://meet.google.com/abc-defg-hij";
  const chat = serve([agent(agreed)], {
    "PUT /v1/moments/m1/meet-link": () => {
      chat.messages = [agent({ ...agreed, join_url: link })];
      return new Response(null, { status: 204 });
    },
  });
  render(<ChatScreen />);
  fireEvent.change(await screen.findByLabelText("Google Meet link"), { target: { value: link } });
  fireEvent.click(button("Add the link"));
  expect(await screen.findByRole("link", { name: "Join the call" })).toHaveProperty("href", link);
});

test("turning down every time shows the new ones the agents found", async () => {
  const incoming = moment({ nickname: "Om", is_mine: false, thought_id: null });
  const chat = serve([agent(incoming)], {
    "POST /v1/moments/m1/answer": () => {
      const again = { ...incoming, round: 2, is_again: true, options: [MONDAY] };
      chat.messages = [agent(again), agent(again, "a2")];
      return new Response(null, { status: 204 });
    },
  });
  render(<ChatScreen />);
  fireEvent.click(await screen.findByRole("button", { name: "None of these, find other times" }));
  await screen.findByText("Other times to talk to Om for 20 minutes");
  expect(chat.bodies).toEqual([{ start: null, round: 1 }]);
  expect(screen.queryByRole("button", { name: /27 December/ })).toBeNull();
  expect(button(/28 December/)).toBeTruthy();
});

test("your agent can be allowed to agree, and told to ask first again", async () => {
  const incoming = moment({ nickname: "Om", is_mine: false, thought_id: null });
  const agreed = moment({ ...incoming, state: "agreed", chosen_start: SUNDAY, way: "phone" });
  const chat = serve([agent(incoming)], {
    "PUT /v1/moments/m1/allow": () => {
      chat.messages = [agent({ ...agreed, agent_may_agree: true })];
      return new Response(null, { status: 204 });
    },
    "DELETE /v1/moments/m1/allow": () => {
      chat.messages = [agent(agreed)];
      return new Response(null, { status: 204 });
    },
  });
  render(<ChatScreen />);
  fireEvent.click(await screen.findByRole("button", { name: "Let my agent agree" }));
  await screen.findByText("Your agent can agree to times with Om by itself.");
  fireEvent.click(button("Ask me first from now on"));
  await waitFor(() => expect(screen.queryByText(/by itself/)).toBeNull());
  expect(screen.getByText("You and Om will talk")).toBeTruthy();
});

test("the asker sees new times, and can look later when none are left", async () => {
  const again = moment({ round: 2, is_again: true });
  const chat = serve([agent(again)], {
    "POST /v1/moments/m1/later": () => {
      chat.messages = [agent(again)];
      return new Response(null, { status: 204 });
    },
  });
  chat.messages = [agent(moment({ state: "out_of_times", options: [], round: 3 }))];
  render(<ChatScreen />);
  fireEvent.click(await screen.findByRole("button", { name: "Try later days" }));
  await screen.findByText("I've offered Riya other times:");
  expect(screen.getAllByRole("listitem").some((item) => /28 December/.test(item.textContent ?? ""))).toBe(true);
});

test("moving a call shows the new times, and changes it only after a yes", async () => {
  const chat = serve([agent({ kind: "move", nickname: "Riya", start: SUNDAY, options: [MONDAY] })], {
    "POST /v1/chat/messages/a1/yes": () => {
      chat.messages = [agent(moment({ round: 2, is_again: true, moved_from: SUNDAY }))];
      return json(chat.messages[0]);
    },
  });
  render(<ChatScreen />);
  await screen.findByText("Move your call with Riya?");
  expect(screen.getByText(/^Agreed now: Sunday/)).toBeTruthy();
  fireEvent.click(button("Yes, change it"));
  await screen.findByText(/The call on Sunday.* is off\./);
  expect(chat.bodies).toEqual([{ words: null }]);
});

test("cancelling asks first, and says so afterwards", async () => {
  const chat = serve([agent({ kind: "cancel", nickname: "Dadi", has_app: false, start: SUNDAY })], {
    "POST /v1/chat/messages/a1/yes": () => {
      chat.messages = [
        agent(moment({ nickname: "Dadi", state: "cancelled", moved_from: SUNDAY, options: [] })),
      ];
      return json(chat.messages[0]);
    },
  });
  render(<ChatScreen />);
  await screen.findByText("Cancel your call with Dadi?");
  expect(screen.getByText(/please let them know yourself/)).toBeTruthy();
  fireEvent.click(button("Yes, cancel it"));
  await screen.findByText("Your call with Dadi is cancelled");
});

test("when no other time fits, the agreed one stands", async () => {
  serve([agent({ kind: "move", nickname: "Riya", start: SUNDAY, options: [] })]);
  render(<ChatScreen />);
  await screen.findByText(/is still on/);
  expect(screen.queryByRole("button", { name: "Yes, change it" })).toBeNull();
});

test("a WhatsApp link is only made when it is asked for", async () => {
  const chat = serve([agent(moment({ nickname: "Dadi", has_app: false, way: "phone" }))], {
    "POST /v1/thoughts/t1/link": () =>
      json({ url: "https://atlas.test/g/x", whatsapp_url: "https://wa.me/?text=x", my_phone: null, opens_chat: false }, 201),
  });
  render(<ChatScreen />);
  await screen.findByText("Waiting for Dadi to pick a time");
  expect(chat.calls).not.toContain("POST /v1/thoughts/t1/link");
  fireEvent.click(button("Get the WhatsApp link"));
  expect(await screen.findByRole("link", { name: "Send on WhatsApp" })).toBeTruthy();
});

test("a refusal is explained, and the message stays in the box", async () => {
  serve([], {
    "POST /v1/chat/messages": () => json({ detail: "Please keep it under 800 letters." }, 422),
  });
  render(<ChatScreen />);
  const box = await screen.findByLabelText("Your message");
  fireEvent.change(box, { target: { value: "hello" } });
  fireEvent.click(button("Send"));
  expect((await screen.findByRole("alert")).textContent).toContain("under 800 letters");
  expect(box).toHaveProperty("value", "hello");
});

test("without internet the message is kept, and goes out later", async () => {
  let isOnline = false;
  const chat = serve([], {
    "POST /v1/chat/messages": () => {
      if (!isOnline) throw new TypeError("offline");
      chat.messages = [me("hello"), agent({ kind: "help", why: "not_understood" })];
      return json(chat.messages, 201);
    },
  });
  render(<ChatScreen />);
  fireEvent.change(await screen.findByLabelText("Your message"), { target: { value: "hello" } });
  fireEvent.click(button("Send"));
  await screen.findByText(/This will be sent when you're back online/);

  isOnline = true;
  act(() => void window.dispatchEvent(new Event("online")));
  await screen.findByText(/I can find a time to talk/);
  expect(screen.queryByText(/back online/)).toBeNull();
});

test("a call card rings the number, or says one is missing", async () => {
  serve([
    agent({ kind: "call", nickname: "Nana", phone: "+919876543210", best_time: SUNDAY }),
    agent({ kind: "call", nickname: "Dadi", phone: null, best_time: null }, "a2"),
  ]);
  render(<ChatScreen />);
  expect(await screen.findByRole("link", { name: "Call Nana" })).toHaveProperty(
    "href",
    "tel:+919876543210",
  );
  expect(screen.getByText("Add Dadi's phone number to call from here.")).toBeTruthy();
});

test("what you just said is shown once, however long the agent thinks", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  let answer: (response: Response) => void = () => undefined;
  const chat = serve([agent({ kind: "help", why: "not_understood" })]);
  const quick = globalThis.fetch;
  vi.stubGlobal("fetch", (path: string, init?: RequestInit) => {
    if (init?.method !== "POST") return quick(path, init);
    chat.messages = [me("hello there")];
    return new Promise<Response>((resolve) => (answer = resolve));
  });
  render(<ChatScreen />);
  fireEvent.change(await screen.findByLabelText("Your message"), {
    target: { value: "hello there" },
  });
  fireEvent.click(button("Send"));
  await screen.findByText("Thinking…");
  await act(() => vi.advanceTimersByTimeAsync(9000));
  expect(screen.getAllByText("hello there")).toHaveLength(1);
  answer(json([], 201));
  await waitFor(() => expect(screen.queryByText("Thinking…")).toBeNull());
  expect(screen.getAllByText("hello there")).toHaveLength(1);
  vi.useRealTimers();
});

test("a reminder shows when it will come, and can be removed", async () => {
  const kept = {
    kind: "reminder" as const,
    reminder_id: "r1",
    what: "buy medicine",
    at: SUNDAY,
    state: "pending" as const,
    is_due: false,
  };
  const chat = serve([agent(kept)], {
    "DELETE /v1/reminders/r1": () => {
      chat.messages = [agent({ ...kept, state: "cancelled" })];
      return new Response(null, { status: 204 });
    },
  });
  render(<ChatScreen />);
  await screen.findByText("buy medicine");
  expect(screen.getByText(/Sunday.*7:00/)).toBeTruthy();
  fireEvent.click(button("Remove"));
  expect(await screen.findByRole("heading", { name: "Reminder removed" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Remove" })).toBeNull();
});

test("a due reminder and the list can both be ticked off", async () => {
  const line = { reminder_id: "r1", what: "call Amma", at: null, state: "fired" as const };
  const chat = serve(
    [
      agent({ ...line, kind: "reminder", is_due: true }, "a1"),
      agent({ kind: "reminders", reminders: [{ ...line, reminder_id: "r2", what: "pay rent" }] }, "a2"),
    ],
    {
      "POST /v1/reminders/r1/done": () => new Response(null, { status: 204 }),
      "POST /v1/reminders/r2/done": () => new Response(null, { status: 204 }),
    },
  );
  render(<ChatScreen />);
  fireEvent.click(await screen.findByRole("button", { name: "Done" }));
  await waitFor(() => expect(chat.calls).toContain("POST /v1/reminders/r1/done"));
  fireEvent.click(button("Done: pay rent"));
  await waitFor(() => expect(chat.calls).toContain("POST /v1/reminders/r2/done"));
});

test("the calendar lists the day, or says how to connect it", async () => {
  const day = { kind: "calendar" as const, start: "2026-12-26T18:30:00Z", end: "2026-12-27T18:30:00Z" };
  const dentist = { title: "Dentist", start: SUNDAY, end: "2026-12-27T14:30:00Z", all_day: false };
  serve([
    agent({ ...day, state: "found", events: [dentist, { ...dentist, title: "", all_day: true }] }, "a1"),
    agent({ ...day, state: "found", events: [] }, "a2"),
    agent({ ...day, state: "not_connected", events: [] }, "a3"),
  ]);
  render(<ChatScreen />);
  expect(await screen.findByText("Dentist")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Sunday, 27 December" })).toBeTruthy();
  expect(screen.getByText("7:00 pm – 8:00 pm")).toBeTruthy();
  expect(screen.getByText("All day")).toBeTruthy();
  expect(screen.getByText("Nothing in your calendar: Sunday, 27 December")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Connect it in Settings" })).toBeTruthy();
});
