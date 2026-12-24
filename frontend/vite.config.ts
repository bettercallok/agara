import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// TODO(akshat): add proxy for /actions, /nudges, /calls, /reminders, /agent
// to http://localhost:8000 so the dev server talks to FastAPI without CORS.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/actions": "http://localhost:8000",
      "/nudges": "http://localhost:8000",
      "/calls": "http://localhost:8000",
      "/reminders": "http://localhost:8000",
      "/agent": "http://localhost:8000",
      "/healthz": "http://localhost:8000",
    },
  },
});
