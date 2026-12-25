import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

const BACKEND = "http://localhost:8000";

/** In development Vite serves the guest page itself, so edits show up at once. */
const guestPageInDev: Plugin = {
  name: "guest-page-in-dev",
  configureServer(server) {
    server.middlewares.use((request, _response, next) => {
      if (request.url?.startsWith("/g/")) request.url = "/guest.html";
      next();
    });
  },
};

export default defineConfig({
  plugins: [react(), guestPageInDev],
  server: { proxy: { "/v1": BACKEND } },
  build: {
    rollupOptions: {
      // The guest page is its own small entry, so Dadi never downloads the whole app.
      input: { app: "index.html", guest: "guest.html", record: "record.html", chat: "chat.html" },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: "tests/setup.ts",
    restoreMocks: true,
    // Times are shown in the phone's own zone, so the tests need a fixed one.
    env: { TZ: "Asia/Kolkata" },
  },
});
