import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import type { GuestMoment, GuestThought } from "../src/features/guest/api";
import { GuestPage } from "../src/features/guest/GuestPage";
import { json } from "./media";

const thought = (changes: Partial<GuestThought> = {}): GuestThought => ({
  from_name: "Om",
  from_photo_url: null,
  from_phone: null,
  nickname: "Dadi",
  listener_language: "hi-IN",
  kind: "voice",
  voice_url: "/f/voice.webm?sig=1",
  duration_ms: 4000,
  photo_url: null,
  words: "I reached home",
  words_language: "en-IN",
  translation: "मैं घर पहुँच गया",
  read_aloud_url: "/f/aloud-1.mp3?sig=1",
  words_state: "ready",
  sent_at: "2026-12-26T10:00:00Z",
  replied: false,
  moment: null,
  ...changes,
});

function serve(answer: () => Response, onReply: () => Response = () => json({}, 201)) {
  const replies: FormData[] = [];
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    if (!path.endsWith("/reply")) return answer();
    replies.push(init?.body as FormData);
    return onReply();
  });
  return replies;
}

const show = (token = "abc") => render(<GuestPage token={token} firstLanguage="en" />);

test("the real voice comes first, then the words in her language", async () => {
  serve(() => json(thought()));
  show();
  const buttons = (await screen.findAllByRole("button")).map((button) => button.textContent);
  expect(buttons[0]).toContain("Om की आवाज़ सुनिए");
  expect(buttons[1]).toContain("पढ़कर सुनाइए");
  expect(screen.getByText("मैं घर पहुँच गया").lang).toBe("hi-IN");
  expect(screen.getByText("यह कंप्यूटर की आवाज़ है, Om की नहीं।")).toBeTruthy();
  expect(document.documentElement.lang).toBe("hi-IN");
});

test("she can call Om in one tap, only when Om shared a number", async () => {
  serve(() => json(thought()));
  const { unmount } = show();
  await screen.findByText("मैं घर पहुँच गया");
  expect(screen.queryByRole("link")).toBeNull();
  unmount();

  serve(() => json(thought({ from_phone: "+919876543210" })));
  show();
  const call = await screen.findByRole("link", { name: "Om को फ़ोन करें" });
  expect(call.getAttribute("href")).toBe("tel:+919876543210");
});

test("a voice opens at once and its words arrive later", async () => {
  let answer = thought({ words: null, translation: null, read_aloud_url: null, words_state: "pending" });
  serve(() => json(answer));
  show();
  expect(await screen.findByText("Om की आवाज़ सुनिए")).toBeTruthy();
  expect(screen.getByText("शब्द लिखे जा रहे हैं…")).toBeTruthy();
  answer = thought();
  expect(await screen.findByText("मैं घर पहुँच गया", {}, { timeout: 3000 })).toBeTruthy();
});

test("she answers by voice without an account", async () => {
  const replies = serve(() => json(thought()));
  show();
  fireEvent.click(await screen.findByRole("button", { name: "बोलकर जवाब दें" }));
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "बोलना शुरू करें" })));
  fireEvent.click(screen.getByRole("button", { name: "बोलना ख़त्म करें" }));
  expect(replies).toHaveLength(0);
  fireEvent.click(screen.getByRole("button", { name: "भेजें" }));
  expect(await screen.findByText("Om तक पहुँच गया")).toBeTruthy();
  expect(replies[0]?.get("kind")).toBe("voice");
  expect(replies[0]?.get("file")).toBeInstanceOf(Blob);
});

test("a written answer goes too, and a refusal keeps what she wrote", async () => {
  let reply = () => json({ detail: "Please wait." }, 429);
  const replies = serve(
    () => json(thought()),
    () => reply(),
  );
  show();
  fireEvent.click(await screen.findByRole("button", { name: "लिखकर जवाब दें" }));
  const box = screen.getByRole<HTMLTextAreaElement>("textbox");
  fireEvent.change(box, { target: { value: "ठीक है बेटा" } });
  fireEvent.click(screen.getByRole("button", { name: "भेजें" }));
  expect((await screen.findByRole("alert")).textContent).toBe("Please wait.");
  expect(box.value).toBe("ठीक है बेटा");

  reply = () => json({}, 201);
  fireEvent.click(screen.getByRole("button", { name: "भेजें" }));
  expect(await screen.findByText("Om तक पहुँच गया")).toBeTruthy();
  expect(replies[1]?.get("words")).toBe("ठीक है बेटा");
});

test("an answer given offline is sent when the connection returns", async () => {
  let isOnline = false;
  serve(
    () => json(thought()),
    () => {
      if (!isOnline) throw new TypeError("offline");
      return json({}, 201);
    },
  );
  show("offline-link");
  fireEvent.click(await screen.findByRole("button", { name: "लिखकर जवाब दें" }));
  fireEvent.change(screen.getByRole("textbox"), { target: { value: "ठीक है" } });
  fireEvent.click(screen.getByRole("button", { name: "भेजें" }));
  expect(await screen.findByText("आपके फ़ोन में सुरक्षित है")).toBeTruthy();

  isOnline = true;
  window.dispatchEvent(new Event("online"));
  expect(await screen.findByText("Om तक पहुँच गया")).toBeTruthy();
});

test("a dead link explains itself, and no signal offers another try", async () => {
  serve(() => json({ detail: "gone" }, 410));
  const { unmount } = show();
  expect(await screen.findByText("This letter can't be opened")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
  unmount();

  let answer = () => Promise.reject<Response>(new TypeError("offline"));
  vi.stubGlobal("fetch", () => answer());
  show();
  const again = await screen.findByRole("button", { name: "Try again" });
  answer = async () => json(thought());
  fireEvent.click(again);
  await waitFor(() => expect(screen.getByText("Om की आवाज़ सुनिए")).toBeTruthy());
});

const TIMES = ["2026-12-27T13:30:00Z", "2026-12-28T04:30:00Z"];
const question: GuestMoment = {
  minutes: 20,
  options: TIMES,
  chosen_start: null,
  none_suited: false,
  join_url: null,
};

/** Serves a letter with a question in it, and answers each tap with `settled`. */
function serveQuestion(settled: () => Response) {
  const taps: unknown[] = [];
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    if (!path.endsWith("/time")) return json(thought({ moment: question }));
    taps.push(JSON.parse(String(init?.body)));
    return settled();
  });
  return taps;
}

test("Dadi taps a time, and sees what was agreed", async () => {
  const link = "https://meet.google.com/abc-defg-hij";
  const taps = serveQuestion(() =>
    json({ ...question, options: [], chosen_start: TIMES[0], join_url: link }),
  );
  show();
  expect(await screen.findByText("Om से 20 मिनट कब बात हो सकती है?")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /रविवार, 27 दिसंबर/ }));

  expect(await screen.findByText("Om से बात तय हो गई")).toBeTruthy();
  expect(screen.getByText(/रविवार, 27 दिसंबर, शाम .*बजे/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "कॉल में जुड़ें" }).getAttribute("href")).toBe(link);
  expect(taps).toEqual([{ start: TIMES[0] }]);
});

test("when no time suits, Dadi is asked to say when", async () => {
  const taps = serveQuestion(() => json({ ...question, options: [], none_suited: true }));
  show();
  fireEvent.click(await screen.findByRole("button", { name: "इनमें से कोई नहीं" }));
  expect(await screen.findByText("इनमें से कोई समय ठीक नहीं")).toBeTruthy();
  expect(taps).toEqual([{ start: null }]);
  // She can still answer in her own voice.
  expect(screen.getByRole("button", { name: "बोलकर जवाब दें" })).toBeTruthy();
});

test("a tap that did not arrive can be tried again, in her own language", async () => {
  serveQuestion(() => json({ detail: "That time has passed." }, 422));
  show();
  fireEvent.click(await screen.findByRole("button", { name: /रविवार/ }));
  expect((await screen.findByRole("alert")).textContent).toBe("जवाब नहीं गया। फिर से कोशिश करें।");
  expect(screen.getByRole("button", { name: /रविवार/ })).toHaveProperty("disabled", false);
});
