import { useCallback, useEffect, useState } from "react";
import { useWords } from "../../voice/words";
import { type Share, shareThought, stopSharing } from "./api";
import { SharePhone } from "./SharePhone";

/** Makes the link as soon as it is shown, then offers WhatsApp, a copy, or cancelling it. */
export function ShareLink({ thoughtId, name }: { thoughtId: string; name: string }) {
  const words = useWords();
  const [share, setShare] = useState<Share | null>(null);
  const [state, setState] = useState<"making" | "ready" | "copied" | "cancelled" | "failed">(
    "making",
  );

  const make = useCallback(async () => {
    setState("making");
    try {
      setShare(await shareThought(thoughtId));
      setState("ready");
    } catch {
      setState("failed");
    }
  }, [thoughtId]);

  useEffect(() => {
    void make();
  }, [make]);

  if (state === "cancelled") {
    return (
      <p className="title" role="status">
        {words.sent.cancelled}
      </p>
    );
  }
  if (state === "failed") {
    return (
      <div className="stack" role="alert">
        <p className="note note--problem">{words.compose.failed}</p>
        <button type="button" className="button button--main" onClick={() => void make()}>
          {words.guest.tryAgain}
        </button>
      </div>
    );
  }
  if (!share) {
    return (
      <p className="title" role="status">
        {words.compose.preparing}
      </p>
    );
  }
  return (
    <section className="stack">
      <h1 className="title">{words.sent.title(name)}</h1>
      <p className="note">{share.opens_chat ? words.sent.bodyInChat(name) : words.sent.body(name)}</p>
      {share.my_phone && <SharePhone thoughtId={thoughtId} name={name} phone={share.my_phone} />}
      {/* A plain link, because phones block windows that a script opens. */}
      <a className="button button--main" href={share.whatsapp_url} target="_blank" rel="noreferrer">
        {words.sent.whatsapp}
      </a>
      <button
        type="button"
        className="button button--quiet"
        onClick={() =>
          void navigator.clipboard.writeText(share.url).then(
            () => setState("copied"),
            () => setState("failed"),
          )
        }
      >
        {state === "copied" ? words.sent.copied : words.sent.copy}
      </button>
      <button
        type="button"
        className="button button--plain"
        onClick={() =>
          void stopSharing(thoughtId).then(
            () => setState("cancelled"),
            () => setState("failed"),
          )
        }
      >
        {words.sent.cancelLink}
      </button>
    </section>
  );
}
