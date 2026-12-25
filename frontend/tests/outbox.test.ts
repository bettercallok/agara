// @vitest-environment node
// jsdom's Blob cannot be stored in IndexedDB, and Node's can.
import { expect, test, vi } from "vitest";
import { HttpError } from "../src/voice/http";
import { flush, sendOrKeep, waiting } from "../src/voice/outbox";
import { json } from "./media";

const note = (path: string) => ({ path, fields: { kind: "voice" }, file: new Blob(["voice"]) });

function stubFetch(answer: () => Promise<Response>) {
  const fetch = vi.fn((_path: string, _init: RequestInit) => answer());
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

const sentId = (fetch: ReturnType<typeof stubFetch>, call: number) =>
  (fetch.mock.calls[call]?.[1].body as FormData).get("client_id");

test("a sent note is not kept", async () => {
  stubFetch(async () => json({ ok: true }));
  expect(await sendOrKeep(note("/sent"))).toEqual({ ok: true });
  expect(await waiting("/sent")).toEqual([]);
});

test("a note recorded offline waits, then goes with the same ID", async () => {
  const offline = stubFetch(async () => Promise.reject(new TypeError("offline")));
  expect(await sendOrKeep(note("/offline"))).toBe("kept");
  expect(await waiting("/offline")).toHaveLength(1);

  const online = stubFetch(async () => json({ ok: true }));
  expect(await flush("/offline")).toHaveLength(1);
  expect(sentId(online, 0)).toBe(sentId(offline, 0));
  expect(await waiting("/offline")).toEqual([]);
});

test("a restarting server keeps the note, and a refusal lets it go", async () => {
  stubFetch(async () => json({}, 503));
  expect(await sendOrKeep(note("/restart"))).toBe("kept");

  stubFetch(async () => json({ detail: "This link has expired." }, 410));
  const refused = sendOrKeep(note("/refused"));
  await expect(refused).rejects.toThrow(HttpError);
  await expect(refused).rejects.toThrow("This link has expired.");
  expect(await waiting("/refused")).toEqual([]);
});

test("one guest link never sends what is waiting for another", async () => {
  stubFetch(async () => Promise.reject(new TypeError("offline")));
  await sendOrKeep(note("/guest/a"));
  const online = stubFetch(async () => json({}));
  expect(await flush("/guest/b")).toEqual([]);
  expect(online).not.toHaveBeenCalled();
});
