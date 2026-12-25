import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { type Person, type Thought } from "../src/features/thoughts/api";
import { RecordScreen } from "../src/features/thoughts/RecordScreen";
import { keepLinks } from "../src/voice/thought";
import { json } from "./media";

const DADI: Person = { id: "dadi", nickname: "Dadi", language: "hi-IN" };

const thought = (changes: Partial<Thought> = {}): Thought => ({
  id: "t1",
  person_id: "dadi",
  from_side: "me",
  reply_to: null,
  kind: "text",
  voice_url: null,
  duration_ms: null,
  photo_url: null,
  words: "I reached home",
  words_language: "en-IN",
  translation: "मैं घर पहुँच गया",
  listener_language: "hi-IN",
  read_aloud_url: null,
  words_state: "ready",
  sent_at: null,
  opened_at: null,
  created_at: "2026-12-26T10:00:00Z",
  ...changes,
});

type Routes = Record<string, () => Response>;

function serve(routes: Routes) {
  const calls: string[] = [];
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    calls.push(key);
    const answer = routes[key];
    if (!answer) throw new Error(`no route for ${key}`);
    return answer();
  });
  return calls;
}

const LINK = { url: "https://atlas.test/g/x", whatsapp_url: "https://wa.me/?text=x", my_phone: null, opens_chat: false };
const ROUTES: Routes = {
  "GET /v1/thoughts?person_id=dadi": () => json([]),
  "POST /v1/thoughts": () => json(thought(), 201),
  "POST /v1/thoughts/t1/link": () => json(LINK, 201),
};

async function writeLine() {
  render(<RecordScreen person={DADI} myName="Om" />);
  fireEvent.click(screen.getByLabelText("Write"));
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "I reached home" } });
  fireEvent.click(screen.getByRole("button", { name: "Get it ready for Dadi" }));
}

test("a line becomes a WhatsApp link, with a preview of what she will see", async () => {
  serve(ROUTES);
  await writeLine();
  const link = await screen.findByRole("link", { name: "Send on WhatsApp" });
  expect(link.getAttribute("href")).toBe(LINK.whatsapp_url);
  expect(screen.getByText("मैं घर पहुँच गया").lang).toBe("hi-IN");
});

test("after a missed call there is something ready to say, and nothing to type", async () => {
  serve({
    ...ROUTES,
    "POST /v1/thoughts/t1/link": () => json({ ...LINK, opens_chat: true }, 201),
  });
  const freeUntil = new Date(2026, 11, 27, 21);
  render(<RecordScreen person={DADI} myName="Om" missedCall={{ freeUntil }} />);
  expect(screen.getByRole("heading").textContent).toBe("Dadi didn't pick up? Leave a few words.");
  const line = "I just tried to call you. I'm free till 9 pm. Call me when you can.";
  expect(screen.getByText(line)).toBeTruthy();

  fireEvent.click(screen.getByLabelText("Write"));
  expect(screen.getByRole<HTMLTextAreaElement>("textbox").value).toBe(line);
  fireEvent.click(screen.getByRole("button", { name: "Get it ready for Dadi" }));
  expect(await screen.findByText("WhatsApp opens on your chat with Dadi. Press send.")).toBeTruthy();

  // The next thought has nothing to do with the call.
  fireEvent.click(screen.getByRole("button", { name: "Send another thought" }));
  expect(screen.getByRole("heading").textContent).toBe("A thought for Dadi");
});

test("sharing your number is off until you choose it", async () => {
  let answer = () => json({}, 503);
  const calls = serve({
    ...ROUTES,
    "POST /v1/thoughts/t1/link": () => json({ ...LINK, my_phone: "+919876543210" }, 201),
    "PATCH /v1/thoughts/t1/link": () => answer(),
  });
  await writeLine();
  const box = await screen.findByRole<HTMLInputElement>("checkbox", { name: /Let Dadi call me/ });
  expect(box.checked).toBe(false);
  expect(calls).not.toContain("PATCH /v1/thoughts/t1/link");

  // A choice that wasn't saved must not look saved.
  fireEvent.click(box);
  expect(await screen.findByRole("alert")).toBeTruthy();
  expect(box.checked).toBe(false);

  answer = () => new Response(null, { status: 204 });
  fireEvent.click(box);
  await waitFor(() => expect(box.checked).toBe(true));
});

test("words that failed can be tried again, and the link still works", async () => {
  const calls = serve({
    ...ROUTES,
    "POST /v1/thoughts": () =>
      json(thought({ translation: null, words_state: "partial", can_retry: true }), 201),
    "POST /v1/thoughts/t1/words": () => json(thought(), 202),
  });
  await writeLine();
  expect(await screen.findByRole("link", { name: "Send on WhatsApp" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Try the words again" }));
  expect(await screen.findByText("मैं घर पहुँच गया")).toBeTruthy();
  expect(calls).toContain("POST /v1/thoughts/t1/words");
});

test("words lost to a restart stop saying they are on their way, and can be tried again", async () => {
  const lost = { words: null, translation: null, words_state: "pending", can_retry: true } as const;
  const reply = thought({ id: "r1", from_side: "them", opened_at: "2026-12-26T10:05:00Z", ...lost });
  let answer = () => json({ detail: "" }, 503);
  serve({
    ...ROUTES,
    "GET /v1/thoughts?person_id=dadi": () => json([reply]),
    "POST /v1/thoughts/r1/words": () => answer(),
  });
  render(<RecordScreen person={DADI} myName="Om" />);
  const again = await screen.findByRole("button", { name: "Try the words again" });
  expect(screen.queryByText("Writing down the words…")).toBeNull();

  fireEvent.click(again);
  expect((await screen.findByRole("alert")).textContent).toBe("That didn't work. Please try again.");
  answer = () => json(thought({ ...reply, words: "घर आओ", words_state: "ready", can_retry: false }), 202);
  fireEvent.click(again);
  expect(await screen.findByText("घर आओ")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Try the words again" })).toBeNull();
});

test("a refusal shows the reason the backend gave", async () => {
  serve({ ...ROUTES, "POST /v1/thoughts": () => json({ detail: "Write a line first." }, 422) });
  await writeLine();
  expect((await screen.findByRole("alert")).textContent).toBe("Write a line first.");
});

test("her reply appears and is marked as opened", async () => {
  const reply = thought({ id: "r1", from_side: "them", reply_to: "t1", translation: "Call me" });
  const calls = serve({
    ...ROUTES,
    "GET /v1/thoughts?person_id=dadi": () => json([reply]),
    "POST /v1/thoughts/r1/opened": () => json(reply),
  });
  render(<RecordScreen person={DADI} myName="Om" />);
  expect(await screen.findByText("Call me")).toBeTruthy();
  await waitFor(() => expect(calls).toContain("POST /v1/thoughts/r1/opened"));
});

test("a playing voice keeps its link when the words arrive", () => {
  const old = thought({ voice_url: "/f/voice.webm?sig=1", read_aloud_url: "/f/aloud-1.mp3?sig=1" });
  const fresh = thought({
    voice_url: "/f/voice.webm?sig=2",
    read_aloud_url: "/f/aloud-2.mp3?sig=2",
  });
  const kept = keepLinks(old, fresh);
  expect(kept.voice_url).toBe("/f/voice.webm?sig=1");
  expect(kept.read_aloud_url).toBe("/f/aloud-2.mp3?sig=2");
});
