import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { GuestPage } from "./GuestPage";

const token = decodeURIComponent(location.pathname.split("/")[2] ?? "");
const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <GuestPage token={token} firstLanguage={document.documentElement.lang} />
    </StrictMode>,
  );
}
