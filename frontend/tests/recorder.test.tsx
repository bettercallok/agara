import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Player } from "../src/voice/Player";
import { Recorder } from "../src/voice/Recorder";
import { track } from "./media";

beforeEach(() => {
  vi.useFakeTimers();
  track.stop.mockClear();
});
afterEach(() => vi.useRealTimers());

const tap = (name: string | RegExp) =>
  act(async () => {
    fireEvent.click(screen.getByRole("button", { name }));
  });

test("records, lets you listen back, and sends only on the last tap", async () => {
  const onSend = vi.fn();
  render(<Recorder sendLabel="Send" isSending={false} onSend={onSend} />);
  await tap("Start recording");
  await act(() => vi.advanceTimersByTimeAsync(4000));
  await tap("Stop recording");

  expect(track.stop).toHaveBeenCalled();
  expect(screen.getByText("Your recording")).toBeTruthy();
  expect(onSend).not.toHaveBeenCalled();
  await tap("Send");
  expect(onSend.mock.calls[0]?.[0].durationMs).toBeCloseTo(4000, -2);
});

test("stops by itself at 30 seconds", async () => {
  render(<Recorder sendLabel="Send" isSending={false} onSend={vi.fn()} />);
  await tap("Start recording");
  await act(() => vi.advanceTimersByTimeAsync(31_000));
  expect(screen.getByText("Your recording")).toBeTruthy();
  expect(screen.getByText("0:30")).toBeTruthy();
});

test("leaving the page turns the microphone off", async () => {
  const { unmount } = render(<Recorder sendLabel="Send" isSending={false} onSend={vi.fn()} />);
  await tap("Start recording");
  unmount();
  expect(track.stop).toHaveBeenCalled();
});

test("a blocked microphone says what to do", async () => {
  vi.spyOn(navigator.mediaDevices, "getUserMedia").mockRejectedValue(new Error("denied"));
  render(<Recorder sendLabel="Send" isSending={false} onSend={vi.fn()} />);
  await tap("Start recording");
  expect(screen.getByRole("alert").textContent).toContain("write instead");
});

test("an expired audio link is renewed once, without another tap", async () => {
  const play = vi
    .spyOn(HTMLMediaElement.prototype, "play")
    .mockRejectedValueOnce(new DOMException("gone", "NotSupportedError"))
    .mockResolvedValue(undefined);
  const renew = vi.fn(async () => "https://files.test/fresh.mp3");
  render(<Player src="https://files.test/old.mp3" label="Listen" renew={renew} />);
  await tap(/Listen/);
  expect(renew).toHaveBeenCalledOnce();
  expect(play).toHaveBeenCalledTimes(2);
  expect(screen.queryByRole("alert")).toBeNull();
});
