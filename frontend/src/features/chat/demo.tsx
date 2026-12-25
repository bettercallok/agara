/**
 * Opens the chat on its own, until the shared app has its home screen.
 *
 * /chat.html is Om, and /chat.html?as=riya is Riya, so two windows can talk to each other.
 * Add &lang=hi for Hindi.
 */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { setSignedInHeaders } from "../../voice/http";
import { WordsProvider, wordsFor } from "../../voice/words";
import { ChatScreen } from "./ChatScreen";

const query = new URLSearchParams(location.search);
setSignedInHeaders(() => ({ "X-Demo-User": query.get("as") ?? "om" }));

const words = wordsFor(query.get("lang") ?? "en");
document.documentElement.lang = words.locale;
const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <WordsProvider value={words}>
        <ChatScreen />
      </WordsProvider>
    </StrictMode>,
  );
}
