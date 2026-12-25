import { useEffect, useRef } from "react";
import { type Delivered, flush } from "./outbox";

/** Sends what is waiting for `path` when the page opens and when the connection returns. */
export function useOutbox<T>(path: string, onDelivered: (sent: Delivered<T>[]) => void): void {
  const callback = useRef(onDelivered);
  useEffect(() => {
    callback.current = onDelivered;
  });

  useEffect(() => {
    let isCurrent = true;
    let isBusy = false;
    async function run() {
      if (isBusy) return;
      isBusy = true;
      try {
        const sent = await flush<T>(path);
        if (isCurrent && sent.length > 0) callback.current(sent);
      } finally {
        isBusy = false;
      }
    }
    void run();
    window.addEventListener("online", run);
    return () => {
      isCurrent = false;
      window.removeEventListener("online", run);
    };
  }, [path]);
}
