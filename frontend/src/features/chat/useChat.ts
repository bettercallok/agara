import { useCallback, useEffect, useRef, useState } from "react";
import { sendOrKeep, waiting } from "../../voice/outbox";
import { useOutbox } from "../../voice/useOutbox";
import { CHAT_PATH, listMessages, listNewer, type Message } from "./api";

// An answer from the other person should show up while you are still looking.
const CHECK_MS = 4000;

export interface Chat {
  messages: Message[] | null;
  /** What was just said, while the agent is still thinking about it. */
  sending: string | null;
  /** Something is saved on this phone, and waits for the internet. */
  isKept: boolean;
  hasFailed: boolean;
  say: (fields: Record<string, string>, shown: string, file?: Blob) => Promise<void>;
  reload: () => Promise<void>;
}

export function useChat(): Chat {
  const [messages, setMessages] = useState<Message[] | null>(null);
  const [sending, setSending] = useState<string | null>(null);
  const [isKept, setIsKept] = useState(false);
  const [hasFailed, setHasFailed] = useState(false);
  const newest = useRef<string | undefined>(undefined);
  const isSending = useRef(false);

  const reload = useCallback(async () => {
    try {
      const fresh = await listMessages();
      newest.current = fresh.at(-1)?.created_at;
      setMessages(fresh);
      setHasFailed(false);
    } catch {
      setHasFailed(true);
    }
  }, []);

  useEffect(() => {
    void reload();
    void waiting(CHAT_PATH).then((items) => setIsKept(items.length > 0));
    const timer = window.setInterval(async () => {
      if (document.hidden || isSending.current) return;
      // Most checks find nothing, so they only ask for what is new. A new message can also
      // change an earlier card, and then everything is loaded again.
      const found = newest.current ? await listNewer(newest.current).catch(() => []) : [];
      if (found.length > 0 || !newest.current) await reload();
    }, CHECK_MS);
    return () => window.clearInterval(timer);
  }, [reload]);

  useOutbox(CHAT_PATH, () => {
    setIsKept(false);
    void reload();
  });

  const say = useCallback<Chat["say"]>(
    async (fields, shown, file) => {
      setSending(shown);
      isSending.current = true;
      try {
        const answer = await sendOrKeep<Message[]>({ path: CHAT_PATH, fields, file });
        if (answer === "kept") setIsKept(true);
        else await reload();
      } finally {
        isSending.current = false;
        setSending(null);
      }
    },
    [reload],
  );

  return { messages, sending, isKept, hasFailed, say, reload };
}
