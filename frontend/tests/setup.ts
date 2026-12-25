import "fake-indexeddb/auto";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { installMedia } from "./media";

if (typeof window !== "undefined") installMedia();

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
